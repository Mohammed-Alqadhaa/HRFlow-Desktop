# Astra's delivered frontend (do not edit)

`frontend/` holds the 11 production files of Astra's Selvedge frontend, revision `selvedge-caca2bb28f2a9c01`,
byte for byte as delivered in `HRFlow-Selvedge-Frontend-1.2.zip`; `frontend.sha256` is her manifest
(SHA-256 `caca2bb28f2a9c019c1dc3f2f0bb1c2b10dbdf2634c1ad9ae1549107e016c098`) and `REVISION.txt` her revision note.

- The installed app serves only the files the manifest lists, and only while their bytes match
  (`hrflow.webhost.host`); `hrflow.webhost.launch` checks the manifest's own hash at start and otherwise
  starts the classic screens. `tests/webhost/test_launch.py` keeps this folder equal to the manifest.
- `.gitattributes` keeps Git from converting the line endings, which would change the hashes.
- Changes to these files are Astra's: a new revision replaces the folder and the pinned hash in
  `hrflow/webhost/launch.py` together.
