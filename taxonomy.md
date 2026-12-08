# Issue taxonomy

Every issue gets **one category and one sub-category**. The owner team is the default for the category, unless the sub-category names a different one.

## CA: Content accuracy · Owner: Subject Content Team
- **CA-1** Factual or conceptual error in slides, reading material or video
- **CA-2** Wrong or outdated code, worked solution or output in teaching material (including a retired model or API used in a notebook)
- **CA-3** Typo, label or display problem (font, formatting)
- **CA-4** Explanation unclear or incomplete (the content is correct, but students can't follow it)

## AQ: Assessment and coding question quality · Owner: Subject Content Team
- **AQ-1** Answer key or test cases wrong: correct code fails
- **AQ-2** Question text, options or expected output wrong or ambiguous (for example, two correct options)
- **AQ-3** Practice or quiz asks a concept that hasn't been taught *yet* (topic order)
- **AQ-4** Quiz set up wrong: question count, marks, timer, attempts, schedule or cohort · *Owner: Content Ops Team*
- **AQ-5** Question setup broken: metadata, starter files or config for one question (often looks like a "network" or "server" error, but only on that question)

## CR: Curriculum and coverage · Owner: Curriculum Team
- **CR-1** Content not created: no deck, video or reading material for a scheduled session
- **CR-2** Session content too long for the slot. **Only counts when the video is over 40 minutes *and* the deck is over 60 slides.**
- **CR-3** Enhancement, feature or feedback request (more examples, dark mode, "too hard"). Owner: Curriculum Team for content, IDE Platform Team for IDE features.
- **CR-4** Syllabus gap or curriculum change request (add, move or remove a topic)
- **CR-5** Topic was assigned as self-learning, but students weren't told

## RA: Resource access and loading · Owner: Content Ops Team
- **RA-1** File or link can't be opened: permission, sign-in or sharing problem
- **RA-2** Video won't play, is the wrong clip, or has bad audio or picture
- **RA-3** Unit not loaded, locked, showing "Coming soon", or mapped to the wrong course

## ID: IDE and coding environment · Owner: IDE Platform Team
- **ID-1** IDE slow to open, or won't open. *Note: a launch time up to about 30 seconds is normal.*
- **ID-2** Workspace reloads **during active use**. *Note: a reload after 30 minutes of inactivity is by design; see NI-2.*
- **ID-3** Run or Submit fails because of the platform (server errors, evaluation stuck), not the student's code
- **ID-4** Runtime or package version out of date (Node, Python packages)

## AD: Assessment delivery · Owner: Learning Portal Team
- **AD-1** Quiz submitted or ended on its own
- **AD-2** Quiz won't start, join or submit
- **AD-3** Score, progress or completion shown or recorded wrong

## RO: Route out (not a Content & Curriculum issue)
- **RO-1** Instructor QA rating dispute → *Instructor QA Team*
- **RO-2** Instructor delivery or attendance → *Academics Team*
- **RO-3** Campus network, Wi-Fi, devices or labs → *Campus IT Team*
- **RO-4** Exam reschedule or re-attempt request → *Assessments Team*

## NI: No action needed
- **NI-1** No issue stated (thanks, "ok", a general question). Reply if there's a question; otherwise close.
- **NI-2** Working as designed, or a step the user missed. Reply with the explanation or the step.
