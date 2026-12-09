# Comic Book in a Day photo archive

The event page links to `/events/comic-book-in-a-day/?photos=1`. The seven BSU images are web exports from the supplied JPEGs. The small versions load on the page; the larger versions load on demand. No Microsoft login, temporary OneDrive links or original EXIF location data are needed. External competition albums remain links to the organizer.

- 2026: BSU banner
- 2025: BSU banner and online/youth winners (see [competition results](https://noblesvillecreates.org/stories/fishers-was-home-to-unbridled-creativity-during-a-record-breaking-comic-book-in-a-day-event/))
- 2024: group and illustrated promotional poster
- 2023: group and winning cover illustrations

From the student-resources directory in an authorized Cloud Shell, use `python3 Comic-Day.zip --layout-only --check` for a read-only check and `python3 Comic-Day.zip --layout-only` to publish the gallery, full-page dot pattern and Connect social link positions. This mode targets only Hosting on bsutad in project tad-student-resources. It checks the currently served app files before staging changes, verifies the staged inventory and rechecks published content. It does not install rules or read or update signups.
