# Risk Assessment

Open **Risk Assessment** from Analysis Studio or select a saved scene on the dashboard. The default-method assessment loads for the selected scene. Use the job context to verify the source, camera type and counting line. If the analysis has a recorded geographic association, **Source and geographic evidence** links to the road segment and applicable stored recommendations.

## SRRI and DQI

SRRI reports relative intervention priority. The default score combines traffic exposure, infrastructure insufficiency, environmental constraints and road-user interactions with weights of 0.25, 0.30, 0.20 and 0.25. The dashboard shows available weight, known contributions and scenario bounds. Missing evidence stays visible and may prevent a complete score. A scenario interval describes assumptions about evidence and has no interpretation as accident probability.

DQI uses its independent evidence-quality method. Its six component disclosures show availability, evidence references and applicable weights. Independent model validation remains a separate requirement.

## Explore assumptions

Open **Experimental methodology and weights** to change evidence assumptions or weights. The dimension weights must sum to 100%. **Calculate assessment** creates an assessment with that effective configuration. Previous assessment records remain available in the project, and the default-method and alternative bounds can be compared on the same scale. **Reset to default methodology** restores the default controls and assessment.

The sensitivity section names the changed assumption and shows baseline and alternative bounds, conditional deltas and contribution changes. Rankings appear only when the engine's existing compatibility rules permit them. Use the missing-evidence list to open the supporting indicator. The inspector retains source state, coverage, normalization, supporting observations and model provenance. Export the displayed assessment as JSON or CSV.

Simulated placements carry a simulation label in the app and in the linked geographic workflow. Use them for software demonstration and review.
