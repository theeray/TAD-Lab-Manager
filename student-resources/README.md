# Student Resources address migration

A one-time Firebase Hosting command for the TAD Student Resources project. This branch is separate from Lab Manager production. The ZIP contains the readable publish.py (as __main__.py) and the 183-destination QR library. Run python3 BSUTAD.zip in a Google Cloud Shell session that can manage tad-student-resources.

This release verifies bsutad.web.app, then forwards the previous address, preserving filters and section links. Rerunning a completed migration checks the published sites. It uses the current Cloud Shell Google login only for the Firebase Hosting API; no credential is included. No changes to Firestore, Authentication, or Lab Manager.

Archive SHA-256: 0d23b8eb448b8fbabfa33cae25b3a9bc005f0b406fde47a16429b028df408514
