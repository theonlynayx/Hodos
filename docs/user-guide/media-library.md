# Media library

Use **Choose media files** or **Choose media folder** to import. You can also drop files from Windows Explorer into the import area. Linked media remain in their original location. Select **Embed a verified copy** to store a copy inside the project. Import feedback distinguishes successful, duplicate, unsupported, unavailable and failed items.

Switch between grid and list views. Filter by media type, analysis availability, association and file state. Search by filename. Import date comes from the project record. Duration uses saved analysis metadata when available. The inspector reads original image capture metadata when the source is verified. Capture-date sorting uses metadata inspected in the current library session and puts unknown dates after known dates.

**Select visible media** adds the current filtered set to the selection. Changing the filter retains selections outside the current view. The selection count and removal action apply to all selected items. Batch preparation includes up to 12 verified items. It opens Studio with those items selected and leaves execution to the user. Removing a media record requires confirmation. Source files and bound scientific evidence are protected.

The inspector keeps Information, Location, Analyses and Provenance separate. Location lists the original EXIF GPS independently from stored associations and opens the selected road or observation in Spatial Map. Analyses opens a saved result in Studio, Analytics or Risk Assessment when supported. Provenance displays the saved attribution, terms and transformations where recorded. A free-form source reference can be preserved as entered.

To recover linked media, open Information, expand **Relink verified media**, and choose the relocated file. Hodos checks the complete SHA-256 checksum. A matching name or size alone cannot restore the link.

To verify Explorer drop manually, open a disposable project and its Media workspace, place Explorer beside Hodos, and select two supported test fixtures and one unsupported file. Drag them together into the Hodos import area. Check that the import summary separates successful and unsupported items. Repeat with a previously imported file and verify that it is counted as already present.
