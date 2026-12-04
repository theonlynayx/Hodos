// These records are explicitly synthetic engineering fixtures, never scientific labels.
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { join } from 'node:path';

const workspace = '[data-annotation-workspace]';
const action = (name) => `[data-annotation-action=${name}]`;
const field = (name) => `[data-annotation-field=${name}]`;

export async function verifyAnnotations({ evaluate, until, select, number, downloads, screenshot, pressKey }) {
  const click = async (selector) => {
    if (!pressKey) return evaluate(`document.querySelector(${JSON.stringify(selector)}).click()`);
    await evaluate(`document.querySelector(${JSON.stringify(selector)}).focus()`);
    return pressKey(' ');
  };
  const ready = (expression, detail) => until(() => evaluate(expression), 10000, detail);
  async function newPanel(task) {
    await ready("Boolean(document.querySelector('[data-annotation-create]'))", 'annotation creation controls');
    await evaluate("document.querySelector('[data-annotation-create]').open = true");
    if (await evaluate(`Boolean(document.querySelector('${field('preset')}'))`)) {
      await select(field('preset'), '');
    }
    const media = await ready("document.querySelector('[data-annotation-create] select[name=media] option:nth-child(2)')?.value",
      'verified project media choices for annotations');
    await select('[data-annotation-create] select[name=media]', media);
    for (const [key, value] of Object.entries({
      a:'fixture-a', b:'fixture-b', reviewer:'fixture-review', title:`Synthetic ${task} fixture`,
      start:'0',end:'30', url:'https://commons.wikimedia.org/wiki/File:Shibuya_Crossing.ogv',
      creator:'Emran Kassim',license:'CC BY 2.0',rights:'Attribution and derivative notice',
      date:'2026-12-02',camera:'fixture-camera',sequence:'fixture-clip',
    })) {
      await number(`[data-annotation-create] [name=${key}]`, value);
    }
    await select(field('task'), task);
    await click('[data-annotation-create] input[name=fixture]');
    if (task === 'passage') await click('[data-annotation-create] input[name=stationary]');
    await click(action('create'));
    const panel = await ready(
      `(() => { const node=document.querySelector('${field('panel')}');
        return node.selectedOptions[0]?.textContent.includes('Synthetic ${task} fixture') && node.value; })()`,
      `created ${task} fixture panel`,
    );
    return panel;
  }

  async function actor(name) {
    await select(field('actor'), name);
    await ready("Boolean(document.querySelector('[data-annotation-frame-image] img')?.naturalWidth)",
      'source-only annotation frame');
  }

  async function contact(label) {
    await ready(`Boolean(document.querySelector('${field('surface')}'))`, 'surface label editor');
    await ready("Boolean(document.querySelector('[data-annotation-frame-image] img')?.naturalWidth)",
      'new annotation frame decoded after navigation');
    async function corner(x,y) {
      await evaluate(`(() => {
        const button = document.querySelector('[data-annotation-frame-image]');
        const rect = button.getBoundingClientRect();
        button.dispatchEvent(new MouseEvent('click',{
          bubbles:true, detail:1, clientX:rect.left+rect.width*${x}, clientY:rect.top+rect.height*${y},
        }));
      })()`);
    }
    if (pressKey) {
      await evaluate("document.querySelector('[data-annotation-frame-image]').focus()");
      await pressKey(' ');
      await ready("Boolean(document.querySelector('[data-annotation-frame-image] svg > circle:not(.annotation-cursor)'))",
        'keyboard starts the draft');
      await pressKey('Escape');
      await ready("!document.querySelector('[data-annotation-frame-image] svg > circle:not(.annotation-cursor)')",
        'keyboard cancels the draft');
      await pressKey('ArrowLeft', true);
      await pressKey('ArrowDown', true);
      await pressKey(' ');
      await ready("Boolean(document.querySelector('[data-annotation-frame-image] svg > circle:not(.annotation-cursor)'))",
        'first cursor position placed with the keyboard');
      await pressKey('ArrowRight', true);
      await pressKey('ArrowDown', true);
      await pressKey(' ');
      const rectangle = await ready("Number(document.querySelector('[data-annotation-frame-image] rect')?.getAttribute('width'))",
        'keyboard-created nonzero annotation rectangle');
      await pressKey('2');
      await pressKey('ArrowRight');
      const adjusted = await evaluate("Number(document.querySelector('[data-annotation-frame-image] rect')?.getAttribute('width'))");
      assert.ok(adjusted > rectangle);
      await screenshot('annotation-keyboard.png');
    } else {
      await corner(.4,.6);
      await ready("Boolean(document.querySelector('[data-annotation-frame-image] svg > circle:not(.annotation-cursor)'))", 'first support corner');
      await corner(.47,.67);
    }
    await select(field('surface'), label);
    await ready(`!document.querySelector('${action('save')}').disabled`, 'contact region captured');
    await click(action('save'));
    await ready("document.querySelectorAll('[data-annotation-record]').length === 1", 'independent surface record saved');
  }

  async function passage(direction) {
    await ready(`Boolean(document.querySelector('${field('direction')}'))`, 'passage direction editor');
    await select(field('direction'), direction);
    await click(action('save'));
    await ready("document.querySelectorAll('[data-annotation-record]').length === 1", 'independent passage saved');
  }

  async function submit(count) {
    await click(field('inspected'));
    await click(action('submit'));
    await ready(`Boolean(document.querySelector('[data-annotation-export=json]'))`, 'immutable own submission');
    assert.equal(await evaluate("document.querySelectorAll('[data-annotation-record]').length"),count);
  }

  async function adjudicate(panel, first) {
    await actor('fixture-review');
    await ready("Boolean(document.querySelector('[data-annotation-case]'))", 'independent comparison available');
    await evaluate("document.querySelector('[data-annotation-case]').open = true");
    await select(field('choose'), first ? 'first' : 'second');
    await number('[data-annotation-case] input[name=reason]', 'Synthetic engineering adjudication');
    await click(action('resolve'));
    await ready(`!document.querySelector('${action('seal')}').disabled`, 'review decision saved');
    await click(action('seal'));
    const files = {};
    for (const extension of ['json','csv']) {
      await ready(`Boolean(document.querySelector('[data-annotation-export=${extension}]'))`, 'sealed reference export');
      const filename = `annotation-${panel}.${extension}`;
      await click(`[data-annotation-export=${extension}]`);
      await until(() => existsSync(join(downloads,filename)),10000,'native annotation export download');
      files[extension] = filename;
    }
    const data = JSON.parse(readFileSync(join(downloads, files.json),'utf8'));
    assert.equal(data.kind,'adjudicated_reference');
    assert.equal(data.panel.origin,'synthetic_fixture');
    assert.equal(data.reference.length,1);
    assert.equal(data.agreement.disagreements,1);
    assert.match(readFileSync(join(downloads,files.csv),'utf8'), /synthetic_fixture/);
    return files;
  }

  const surface = await newPanel('surface');
  await actor('fixture-a');
  await click(action('next'));
  await ready("document.querySelector('[data-annotation-field=frame]').value === '1'", 'prepared frame navigation');
  await contact('sidewalk');
  await submit(1);
  await actor('fixture-b');
  await ready(`Boolean(document.querySelector('${field('surface')}'))`, 'blind second annotator editor');
  assert.equal(await evaluate("document.querySelectorAll('[data-annotation-record]').length"),0);
  await contact('road');
  await submit(1);
  const surfaceFiles = await adjudicate(surface,true);
  await evaluate("document.querySelector('[data-annotation-workspace]').scrollIntoView()");
  await screenshot('annotation-review.png');

  const passages = await newPanel('passage');
  await actor('fixture-a');
  await click(action('next'));
  await ready("Boolean(document.querySelector('[data-annotation-frame-image] img')?.naturalWidth)", 'next source frame decoded');
  await passage('negative_to_positive');
  await submit(1);
  await actor('fixture-b');
  await passage('positive_to_negative');
  await submit(1);
  const passageFiles = await adjudicate(passages,false);
  await evaluate("document.querySelector('[data-annotation-workspace]').scrollIntoView()");
  await screenshot('annotation-passage.png');
  return {surface, passages, surfaceFiles, passageFiles, synthetic: true, blind: true};
}

export async function verifyReopenedAnnotations({ evaluate, until, annotation }) {
  await evaluate("document.querySelector('[data-workspace=models]').click()");
  for (const id of [annotation.surface, annotation.passages]) {
    await until(() => evaluate(`Boolean(document.querySelector('[data-annotation-field=panel] option[value="${id}"]'))`),
      10000, 'persisted annotation panel after restart');
    await evaluate(`(() => {
      const select = (name,value) => { const el=document.querySelector(` +
      "`[data-annotation-field=${name}]`" +
      `); el.value=value; el.dispatchEvent(new Event('change',{bubbles:true})); };
      select('panel',${JSON.stringify(id)}); })()`);
    await until(() => evaluate("Boolean(document.querySelector('[data-annotation-field=actor]'))"),10000,'restored roles');
    await evaluate(`(() => { const el=document.querySelector('[data-annotation-field=actor]');
      el.value='fixture-review'; el.dispatchEvent(new Event('change',{bubbles:true})); })()`);
    await until(() => evaluate("Boolean(document.querySelector('[data-annotation-case]') && document.querySelector('[data-annotation-export=json]'))"),
      10000, 'restored sealed disagreement and reference');
  }
}
