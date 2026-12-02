Claude data exports — inbox for the project backup
====================================================

The backup reads this folder. It never changes or deletes anything here.

1. CONVERSATIONS (most important)
   In Claude: Settings > Privacy > Export data. Open the email (links expire after 24 hours and may
   work only once) and download, without unzipping:
     conversations-000.zip (and -001, -002 … if present), projects-000.zip,
     frames-000.zip, claude_code_cloud-000.zip, and the manifest-....json file.
   Every new or changed chat, prompt and reply is detected and kept from then on, even if you later
   delete the chat in Claude. Export after each working session, or at least weekly: chats newer
   than your last export are not backed up yet.

2. memory/       optional memory snapshots: copy the text from Claude's memory settings and save it
                 here as memory-YYYY-MM-DD.md
3. attachments/  copies of files used in chats (PDFs Claude made for you, files you attached).
                 The export contains only their names. Any file name works.

Old exports can be deleted any time; the backup keeps everything it has already captured.
