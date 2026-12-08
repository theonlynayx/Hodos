# Analysis Studio

Open a project and choose **Analysis Studio**. The media library, viewer and analysis inspector form one workspace. Drag either divider or focus it and use the arrow keys. Collapse the side panes or expand the viewer from the workspace toolbar. The side panes scroll independently.

## Choose media and results

Search or filter the media library, then select an image or video. Video cards display the available source duration. Hodos opens a completed analysis associated with the selected media when one is available. Choose a different saved analysis from the media-specific selector or the **Analysis history** tab. A linked file must match the saved analysis before Hodos draws predictions on its preview. Use **Open Media to relink** if a file has moved or changed.

## Review a scene

Use **Fit preview** to return to a fitted view or **Actual size** to see source pixels at their decoded dimensions. The zoom control enlarges the source and its overlays together. Drag the preview to pan when it overflows. In geometry editing, clicks place geometry vertices instead.

For video, use play and pause, the position slider, analyzed-frame buttons, the filmstrip or playback speed. Predictions appear only at a timestamp supported by the saved result. Seeking temporarily clears the overlay. The viewer labels current, reused and unavailable semantic masks. Toggle boxes, instance masks, semantic surfaces, trajectories or geometry as supported by the result. The download button exports the saved result JSON.

## Configure and run

Open **Local analysis** and select the task. Scene understanding uses the selected detector, instance and semantic settings with the existing model registry. Experimental models require explicit authorization. Expand **Advanced configuration** for confidence, device, sampling, camera mode, counting geometry, occupation regions and class selection. Counting lines and zones require supported stationary footage. Batch processing applies one configuration to compatible selected files. Use **Add to batch** in the library, then queue the selection. Progress, cancellation and retained job states remain available while the engine runs.

## Interpret the results

The result pane separates counts of detections across frames from tracks, directional passages and zone events. Photographs show spatial detections and mask evidence without video metrics. Analyzed and decoded frames are reported separately. Processing time measures elapsed analysis time. Fresh and reused semantic masks have separate counts. Use **Analytics**, **Risk Assessment**, or the geographic observation action to continue with the same analysis. Geographically simulated placements remain distinct from verified field evidence.
