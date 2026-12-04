# How to annotate a Hodos panel

## Before you start

A coordinator chooses the same source for two independent annotators and a separate adjudicator. Use short pseudonyms such as assigned numbers. Keep the mapping to real names outside the project. Start with a pilot and compare labeling rules before starting development or confirmation work. Open a local project, then open **Model Lab → Scientific annotations**. Use **Create panel** and choose a prepared panel or previously imported project media. In a custom panel, record the source attribution, license, camera and sequence group and the exact frame window. Passage panels require a stationary clip and a fixed directed line. The **Synthetic test only** option is reserved for engineering fixtures.

## Record support and passages

1. Select your assigned **Working identity**. Leave the panel in source-only mode. Other raters' work and model predictions should never inform your first submission.
2. For a surface panel, use **Previous** and **Next** to inspect every sampled frame. For each visible pedestrian under review, click two corners around their feet or the visible support patch. Keep the box tight. The rectangle is in the image and does not measure physical space.
3. Choose the label and certainty. Two feet on a distinguishable sidewalk means **Sidewalk**. Ground contact in the visible carriageway means **Road**, including crossing paint within that surface. One foot on each means **Boundary or mixed**. A visible plaza or distinguishable shared surface without a supported road or sidewalk distinction can be **Other visible surface**, with a short note. If you can see the contact and cannot identify the surface, use **Unknown** or **Uncertain**. If a car, crowd or frame edge hides the contact, mark its estimated area and choose **Unobservable**. Record the reason in notes.
4. For a passage panel, use **Video playback** and **Use playback position**, then step to the first reliably visible crossing frame. The dot denotes the end of the fixed line. Look from the start toward the dot. The right-hand side of that direction is positive. With a vertical line pointing downward, the image-left side is positive. With a horizontal line pointing right, the lower side is positive. Choose **Negative to positive** when the object moves onto the positive side, and the reverse label for the reverse crossing. An object ending on the line is not yet a crossing. When occlusion prevents an exact crossing or direction, record an uncertain event and explain the gap. Use anonymous clip-local object IDs if helpful. Record a repeated crossing only when a real return transition occurs after the cooldown. Do not infer traffic legality.
5. Save each observation. Before submitting, select a saved observation to correct its frame, class, label or notes. Keep the same assigned line and image slots. Specify frame coordinates using the exact frame input. A change becomes a new revision.
6. After reviewing the complete window or all sampled frames, mark the inspection box and select **Submit independently**. Export your submitted JSON. A genuinely inspected empty window can be submitted with zero records. The reviewer makes decisions after both submissions.

### Keyboard geometry

Tab to the source frame. Move the marker with the arrow keys and hold Shift for a larger step. Use Enter or Space to place each corner. After drawing, press 1 or 2 and move that corner with the arrows. Escape clears the current edit. Select an existing record with Tab and Enter to revise it, and use Save to commit the revision. The Support coordinates disclosure also accepts the four normalized values.

## Review and export

Select the separate adjudicator identity once both submissions are in. Open each agreement, disagreement or unpaired item. Compare the two original observations, time and geometry. Keep the most defensible existing revision or exclude the item with a reason. Preserve genuinely ambiguous labels. Seal the reference once every item has a decision. Export JSON for deterministic evaluation and CSV for the summary. Store them in the protected evidence folder with the originating project and media manifest. Exported JSON contains image and event provenance and revision history. Do not share private identity mappings or restricted media.

## Human work before final validation

1. Arrange two annotators and an adjudicator. Run and review the Shibuya pilot first. Keep its labels outside the development and confirmation totals.
2. Review the confirmation staging inventory. Add at least one distinct fixed camera for passage scoring and enough eligible events to reach 50 per primary cohort. Select positive and empty windows, varied light and visibility, mixed road users and visible road/sidewalk boundaries before model evaluation.
3. Collect at least 50 certain sidewalk contacts and 50 certain road contacts across at least three independent camera groups. Include boundary, ambiguous, occluded and unsupported cases. Only start confirmation after roles, membership, geometry and methods are fixed.
4. Protect and export independently submitted and adjudicated records. Score the frozen model contrast only after adjudication. If camera, class or event coverage falls short, report the narrower scope.

Plan 15–30 minutes per rater for a pilot including instruction review. For a principal cohort, 100 contact cases at about 20–45 seconds each plus 50 passages at about 20–40 seconds each, with replays, can take roughly 65–125 minutes per rater. Allow 30–90 more minutes of adjudication. Roughly 3–6 person-hours per cohort is a planning range after media selection. Crowded footage and additional road-user strata can extend it.

See the [scientific protocol](../scientific-methodology/annotation-validation.md) and [available catalog and dataset access](../datasets/annotation-panels.md).
