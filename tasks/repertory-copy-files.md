# A shared character gets its own files

The job text is `repertory_copy_files <character_id>` (084, 12 Dec 2026). An admin approved a character for the
shared library. Its record still points at its owner's files; you copy them into the shared copy's own folder so it
keeps working for everyone even when the owner deletes or rebuilds theirs.

1. `bin/hub repertory_files_get character_id=<id> > work/cf/get.json` (`own_files` true: already done, stop).
2. `python3 tools/repertory_files.py copy work/cf/get.json --out work/cf/save.json`: downloads parts.json and every
   file it names (and the still sheet), uploads each with `upload_url kind=character file_name=<id>/<path>`, checks
   each upload is there, then writes the save file.
3. `bin/hub repertory_files_save @work/cf/save.json`. A file that cannot be downloaded (the owner already deleted it)
   is not a reason to save a half copy: stop and say which file in the run's result; the shared copy keeps working
   from wherever its files still are.
