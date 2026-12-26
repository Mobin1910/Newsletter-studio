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

## The 1 April handover: the Vicar and the office bearers

The parish year starts on 1 April. Both the Vicar and the office bearers are confirmed for each new year. The
rules are in [`app/core/handover.py`](../app/core/handover.py).

| When | What the secretary sees |
|---|---|
| 30, 15, 5, 2 and 1 days before 1 April | A countdown on the home page: the days left, *Update office bearers*, and a close button. Each step shows until it is closed; the next step shows again. |
| Opening the app on or after 1 April | *The Vicar and office bearers may have changed*, with two questions: **Is Rev. … still the Vicar?** and **Are the office bearers the same?** (listing who is printed now). *Continue* once both are answered; *Remind me next time* asks again at the next opening. |

**The Vicar**
- *Yes, the same Vicar* confirms the Vicar for the year.
- *No, a new Vicar* records the change and opens Settings › Vicar's photo and signature. Until the new
  Vicar's **name, photograph and signature** replace the previous ones (or the signature is removed):
  - the previous photo and signature are marked in the issue as the previous Vicar's;
  - the newsletter cannot be generated (it is listed among the things still to do);
  - *Mark as reviewed* on the Vicar page is refused, naming what is still the previous Vicar's.
- The Vicar's name is entered on that page (*The Vicar's name*). If it is empty, the name of the office bearer
  whose role starts with "Vicar" is used for the question.

**The office bearers**
- *Yes, the same* confirms them; *No, they changed* opens Settings › Office bearers.
- They can be typed in, or **imported from an Excel sheet**: *Download Excel sheet* saves the current list
  (Role, Name, Email, Phone number(s), Tenure start, Tenure end); change it for the new year and
  *Import from Excel…*. A preview shows what is unchanged, new and no longer listed before anything is
  replaced, and confirming it marks the office bearers as reviewed for the year. Rows without a Role or Name
  stop the import with their row numbers; headers typed differently ("Designation", "Mobile") are understood.
  The sheet is read on this computer only.

**Both**
- A confirmation made from 1 March counts for the coming year, so new office bearers or a new Vicar entered in
  March are not asked about again on 1 April.
- These two yearly reviews follow 1 April instead of a rolling twelve months; the other yearly reviews are
  unchanged.
- Nothing is changed or hidden automatically. The reminders appear only inside Newsletter Studio, when it is
  opened: no system notifications, no network.

Tests: `tests/test_handover.py`, `tests/test_office_bearers_sheet.py`.
