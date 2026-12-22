# A new secretary, and the yearly change of office bearers

## Starting on a new computer: the parish setup file

The installer contains no parish information (the repository and the builds never carry parish data).
The parish's details travel separately, in a password-protected **parish setup file** (`.kparish`).

**Making it** (on the computer that produced the last issue): Settings › Backup and restore ›
*Create parish setup file…*. It holds:
- the parish profile: church identity, addresses and contacts, office bearers, organisations, prayer
  groups, fellowships, giving and Parish Directory App details, with their review dates;
- the church images (seal, QR codes, Vicar's photo and signature, page background) and the imported
  Koinonia typefaces;
- settings and palette history;
- the latest published issue, so the library shows it and the next issue continues its volume number and
  palette rotation. Drafts and other issues are not included.

It is encrypted (AES-256-GCM, scrypt key) like a backup. Send the file, and tell the password separately.

**Opening it** (on the new computer): when Newsletter Studio first starts, it offers *Open parish setup
file*. A setup file in Downloads, Desktop or Documents is found and named; another can be chosen. Asking for
the password, it then installs the details and shows what was loaded. *Set up by hand* starts the usual
Parish Setup instead. The setup file can also be opened later from the home page while setup is unfinished.

## The 1 April handover

Office bearers change every year on 1 April. The rules are in [`app/core/handover.py`](../app/core/handover.py).

| When | What the secretary sees |
|---|---|
| 30, 15, 5, 2 and 1 days before 1 April | A countdown on the home page: the days left, *Update office bearers*, and a close button. Each step shows until it is closed; the next step shows again. |
| Opening the app on or after 1 April | A message: *The office bearers may have changed*, listing who is printed now. *Update office bearers* opens Settings › Office bearers; *They are still the same* confirms them; *Remind me next time* asks again at the next opening. |

- **Confirming** the office bearers means *Mark as reviewed* in Settings › Office bearers, or *They are still
  the same* in the message. A confirmation made from 1 March counts for the coming year, so a secretary who
  enters the newly elected office bearers in March is not reminded again on 1 April.
- The office bearers' yearly review now follows 1 April instead of a rolling twelve months from the last
  review. The other yearly reviews are unchanged.
- Nothing is changed or hidden automatically: the current office bearers stay in use until they are edited.
- The reminders appear only inside Newsletter Studio, when it is opened. It sends no system notifications
  and uses no network.

Tests: `tests/test_handover.py`.
