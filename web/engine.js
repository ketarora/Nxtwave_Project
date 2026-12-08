/* Client-side deterministic mirror engine matching triage_engine.py
   so the app works identically both on Python server (/api/*) AND standalone static hosting. */

window.TriageEngine = (() => {
  const TAXONOMY = {
    "CA-1": { category: "CA", cat_name: "Content accuracy", owner: "Subject Content Team", desc: "Factual or conceptual error in slides, reading material or video" },
    "CA-2": { category: "CA", cat_name: "Content accuracy", owner: "Subject Content Team", desc: "Wrong or outdated code, worked solution or output in teaching material" },
    "CA-3": { category: "CA", cat_name: "Content accuracy", owner: "Subject Content Team", desc: "Typo, label or display problem (font, formatting)" },
    "CA-4": { category: "CA", cat_name: "Content accuracy", owner: "Subject Content Team", desc: "Explanation unclear or incomplete" },
    "AQ-1": { category: "AQ", cat_name: "Assessment and coding question quality", owner: "Subject Content Team", desc: "Answer key or test cases wrong: correct code fails" },
    "AQ-2": { category: "AQ", cat_name: "Assessment and coding question quality", owner: "Subject Content Team", desc: "Question text, options or expected output wrong or ambiguous" },
    "AQ-3": { category: "AQ", cat_name: "Assessment and coding question quality", owner: "Subject Content Team", desc: "Practice or quiz asks a concept not taught yet (topic order)" },
    "AQ-4": { category: "AQ", cat_name: "Assessment and coding question quality", owner: "Content Ops Team", desc: "Quiz set up wrong: question count, marks, timer, attempts, schedule or cohort" },
    "AQ-5": { category: "AQ", cat_name: "Assessment and coding question quality", owner: "Subject Content Team", desc: "Question setup broken (looks like network/server error on one question)" },
    "CR-1": { category: "CR", cat_name: "Curriculum and coverage", owner: "Curriculum Team", desc: "Content not created for a scheduled session" },
    "CR-2": { category: "CR", cat_name: "Curriculum and coverage", owner: "Curriculum Team", desc: "Session too long (video >40m AND deck >60 slides)" },
    "CR-3": { category: "CR", cat_name: "Curriculum and coverage", owner: "Curriculum Team", desc: "Enhancement, feature or feedback request" },
    "CR-4": { category: "CR", cat_name: "Curriculum and coverage", owner: "Curriculum Team", desc: "Syllabus gap or curriculum change request" },
    "CR-5": { category: "CR", cat_name: "Curriculum and coverage", owner: "Curriculum Team", desc: "Topic assigned as self-learning without telling students" },
    "RA-1": { category: "RA", cat_name: "Resource access and loading", owner: "Content Ops Team", desc: "File or link can't be opened (permission/sign-in/sharing)" },
    "RA-2": { category: "RA", cat_name: "Resource access and loading", owner: "Content Ops Team", desc: "Video won't play, wrong clip, or bad audio/picture" },
    "RA-3": { category: "RA", cat_name: "Resource access and loading", owner: "Content Ops Team", desc: "Unit not loaded, locked, 'Coming soon', or wrong course" },
    "ID-1": { category: "ID", cat_name: "IDE and coding environment", owner: "IDE Platform Team", desc: "IDE slow to open (>30s) or won't open" },
    "ID-2": { category: "ID", cat_name: "IDE and coding environment", owner: "IDE Platform Team", desc: "Workspace reloads during active use" },
    "ID-3": { category: "ID", cat_name: "IDE and coding environment", owner: "IDE Platform Team", desc: "Run or Submit fails due to platform (server error / eval stuck)" },
    "ID-4": { category: "ID", cat_name: "IDE and coding environment", owner: "IDE Platform Team", desc: "Runtime or package version out of date" },
    "AD-1": { category: "AD", cat_name: "Assessment delivery", owner: "Learning Portal Team", desc: "Quiz submitted or ended on its own" },
    "AD-2": { category: "AD", cat_name: "Assessment delivery", owner: "Learning Portal Team", desc: "Quiz won't start, join or submit" },
    "AD-3": { category: "AD", cat_name: "Assessment delivery", owner: "Learning Portal Team", desc: "Score, progress or completion shown or recorded wrong" },
    "RO-1": { category: "RO", cat_name: "Route out", owner: "Instructor QA Team", desc: "Instructor QA rating dispute" },
    "RO-2": { category: "RO", cat_name: "Route out", owner: "Academics Team", desc: "Instructor delivery or attendance" },
    "RO-3": { category: "RO", cat_name: "Route out", owner: "Campus IT Team", desc: "Campus network, Wi-Fi, devices or labs" },
    "RO-4": { category: "RO", cat_name: "Route out", owner: "Assessments Team", desc: "Exam reschedule or re-attempt request" },
    "NI-1": { category: "NI", cat_name: "No action needed", owner: "Support Team", desc: "No issue stated (thanks, ok, general question)" },
    "NI-2": { category: "NI", cat_name: "No action needed", owner: "Support Team", desc: "Working as designed or missed user step" },
  };

  const RESOLUTION = new Set(["CA-1","CA-2","CA-3","CA-4","AQ-1","AQ-2","AQ-3","AQ-4","AQ-5","CR-1","CR-2","CR-5","RA-1","RA-2","RA-3","ID-1","ID-2","ID-3","ID-4","AD-1","AD-2","AD-3"]);
  const INITIATIVES = new Set(["CR-3","CR-4"]);
  const ROUTE_OUT = new Set(["RO-1","RO-2","RO-3","RO-4"]);
  const P0_OVERRIDE = new Set(["CA-1","CA-2","AQ-1","AQ-2","AQ-4","AQ-5","RA-1","RA-2","RA-3","CR-1","CR-2"]);
  const LI_PTS = { Blocks: 3, Major: 2, Minor: 1, None: 0 };

  const IGNORED_QUOTES = new Set([
    "you need access. request access.", "coming soon", "submitted",
    "network error", "internal server error 502", "server not started",
    "evaluation pending", "model retired", "too hard",
  ]);
  const STOPWORDS = new Set([
    "this","that","with","from","have","they","been","today","students","student",
    "same","also","keeps","saying","getting","issue","problem","please","check",
    "when","during","while","other","problems","questions","work","fine","about",
    "section","multiple","several","there","their","just","only","after","around",
    "minute","minutes","mark","another",
  ]);

  function getQueue(sub) {
    if (RESOLUTION.has(sub)) return "Resolution";
    if (INITIATIVES.has(sub)) return "Initiatives";
    if (ROUTE_OUT.has(sub)) return "Route out";
    return "Close";
  }

  function getOwner(sub, isIdeFeature) {
    if (sub === "CR-3" && isIdeFeature) return "IDE Platform Team";
    return TAXONOMY[sub]?.owner || "Support Team";
  }

  function scoreToPrio(score) {
    if (score >= 7) return ["P0", "2 days"];
    if (score >= 5) return ["P1", "1 week"];
    if (score >= 3) return ["P2", "2 weeks"];
    if (score >= 1) return ["P3", "1 month"];
    return ["P4", "1 quarter"];
  }

  function computeReach(clusterSize, uniqueUnis, classWide) {
    if (clusterSize >= 5 || uniqueUnis >= 3 || classWide) return 2;
    if (clusterSize >= 2) return 1;
    return 0;
  }

  function formatPriorityReason(ptsLi, ptsSo, ptsLc, ptsRc, ptsWa, total, prio, ov, size, unis, classWide) {
    const parts = [`${size} report${size !== 1 ? "s" : ""}`];
    if (unis) parts.push(`${unis} uni${unis !== 1 ? "s" : ""}`);
    if (classWide) parts.push("class-wide");
    const fmt = n => (n >= 0 ? `+${n}` : `${n}`);
    const ovTxt = ov ? "Yes (content defect P0 override)" : "No";
    return `LearningImpact:${fmt(ptsLi)}, StudentOutcomes:${fmt(ptsSo)}, LiveClass:${fmt(ptsLc)}, Reach:${fmt(ptsRc)} (${parts.join(", ")}), Workaround:${fmt(ptsWa)} => Score:${total} (${prio}; Override:${ovTxt})`;
  }

  function hasAny(t, words) { return words.some(w => t.includes(w)); }
  function slugify(s) { return (s || "").toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, ""); }

  function parseLoadSeconds(t) {
    if (!hasAny(t, ["open","load","launch","start","type anything","created"])) return null;
    if (hasAny(t, ["reload","refresh","inactivity","idle","lunch","came back"])) return null;
    const rng = t.match(/(\d+(?:\.\d+)?)\s*[-–to]+\s*(\d+(?:\.\d+)?)\s*(?:seconds?|secs?)\b/);
    if (rng) return parseFloat(rng[2]);
    const sng = t.match(/(\d+(?:\.\d+)?)\s*(?:seconds?|secs?)\b/);
    if (sng) return parseFloat(sng[1]);
    const mn = t.match(/(\d+(?:\.\d+)?)\s*(?:minutes?|mins?)\b/);
    if (mn) return parseFloat(mn[1]) * 60;
    return null;
  }

  function parseInactivityMinutes(t) {
    if (!hasAny(t, ["reload","refresh"])) return null;
    if (!hasAny(t, ["lunch","came back","away","inactivity","idle","break","left my","stepped"])) return null;
    const hr = t.match(/(\d+(?:\.\d+)?)\s*(?:hours?|hrs?)\b/);
    if (hr) return parseFloat(hr[1]) * 60;
    const mn = t.match(/(\d+(?:\.\d+)?)\s*(?:minutes?|mins?)\b/);
    if (mn) return parseFloat(mn[1]);
    return t.includes("lunch") ? 30 : null;
  }

  function parseVideoAndSlides(t) {
    let vid = null;
    const vpats = [
      /(\d+(?:\.\d+)?)\s*[-–]?\s*(?:minutes?|mins?|min|m)\s*(?:long\s*)?video/,
      /video(?:\s+is|\s+of|\s+duration|\s*:)?\s*(?:around|about|roughly)?\s*(\d+(?:\.\d+)?)\s*[-–]?\s*(?:minutes?|mins?|min|m)\b/,
      /(\d+(?:\.\d+)?)\s*[-–]?\s*(?:hours?|hrs?)\s*video/,
      /video(?:\s+is|\s+of|\s*:)?\s*(\d+(?:\.\d+)?)\s*[-–]?\s*(?:hours?|hrs?)\b/,
    ];
    for (let i = 0; i < vpats.length; i++) {
      const m = t.match(vpats[i]);
      if (m) { vid = i >= 2 ? parseFloat(m[1]) * 60 : parseFloat(m[1]); break; }
    }
    let slides = null;
    const spats = [
      /(\d+)\s*[-–]?\s*slides?\b/,
      /(?:deck|slides?|ppt)(?:\s+has|\s+of|\s+with|\s*:)?\s*(\d+)\s*slides?\b/,
      /deck\s+of\s+(\d+)\b/,
    ];
    for (const p of spats) {
      const m = t.match(p);
      if (m) { slides = parseInt(m[1], 10); break; }
    }
    return { video_minutes: vid, deck_slides: slides };
  }

  function buildClusterKey(course, university, text, sub) {
    const t = text.toLowerCase();
    const cs = slugify(course || "general");
    const us = slugify(university || "unknown");
    if (sub === "RO-3") return `${us}::${cs}::campus_network`;
    if (sub === "ID-2" && (t.includes("reload") || t.includes("refresh"))) return `${cs}::id-2::ide_active_reload`;
    if (sub === "ID-4" && t.includes("node") && (t.includes("14") || t.includes("18"))) return `${cs}::id-4::node_version_18`;
    if (sub === "CA-3" && (t.includes("pritn") || (t.includes("slide 3") && t.includes("session 2")))) return `${cs}::ca-3::session2_slide3_pritn`;
    if (sub === "CA-2" && (t.includes("retired") || t.includes("text-davinci-003")) && t.includes("session 7")) return `${cs}::ca-2::session7_retired_model`;
    const qm = t.match(/\b(?:module\s+)?quiz\s+(\d+)\b/);
    if (qm && ["AD-1","AD-2","AQ-4"].includes(sub)) return `${cs}::${sub.toLowerCase()}::quiz_${qm[1]}`;

    const quotes = [...text.matchAll(/['"]([^'"]{3,48})['"]/g)].map(m => m[1]);
    for (const q of quotes) {
      const ql = q.trim().toLowerCase();
      if (!IGNORED_QUOTES.has(ql) && !ql.startsWith("pritn") && !ql.includes("model ")) {
        return `${cs}::${sub.toLowerCase()}::${slugify(ql)}`;
      }
    }
    const cap = text.match(/\b([A-Z][a-z]+(?:\s+(?:with|of|to|in|and|[A-Z][a-z]+)){1,3})\b/);
    if (cap) {
      const cl = cap[1].toLowerCase();
      if (!["university","python programming","web development","cloud computing","sql","genai foundations","internal server error","matrix"].includes(cl)) {
        return `${cs}::${sub.toLowerCase()}::${slugify(cl)}`;
      }
    }
    const sm = t.match(/\bsession\s+(\d+)\b/);
    if (sm) return `${cs}::${sub.toLowerCase()}::session_${sm[1]}`;
    const tokens = [...new Set((t.match(/[a-z0-9]+/g) || []).filter(w => w.length > 3 && !STOPWORDS.has(w)))].sort();
    return `${cs}::${sub.toLowerCase()}::${tokens.slice(0, 4).join("_") || "misc"}`;
  }

  function detectSignals(issue) {
    const text = (issue.raw_text || "").trim();
    const t = text.toLowerCase();
    const course = (issue.course || "").trim();
    const university = (issue.university || "").trim();
    const loadSecs = parseLoadSeconds(t);
    const idleMins = parseInactivityMinutes(t);
    const { video_minutes: vidMins, deck_slides: slides } = parseVideoAndSlides(t);
    const refPasses = hasAny(t, ["get help solution","reference solution","official solution","sample solution","model solution"])
      && hasAny(t, ["passes","passed","works","succeeds"]);
    const singleQ = (t.includes("network error") || t.includes("server error"))
      && hasAny(t, ["other questions","other problems","only on that question","only on this question","submit fine","problems work","questions work"]);
    const campusOnly = hasAny(t, ["campus wi-fi","campus wifi","wi-fi in lab","wifi in lab","on campus only","at home it works","works fine at home","campus network"]);

    let sub = null, isIdeFeature = false, confidence = 0.94, needsReview = false, reviewFlag = "", rationale = "", suggestedReply = "";

    if (/^[\s"']*(ok|okay|thanks|thank you|got it|cool|nice|great)[.!,\s"']*$/.test(t) ||
        ((t.includes("thanks") || t.includes("thank you")) && t.includes("session was") && !hasAny(t, ["but","error","fail","wrong","issue","can't","cannot","slow"]))) {
      sub = "NI-1"; rationale = "Positive acknowledgment with no actionable issue stated (NI-1).";
    } else if (hasAny(t, ["is there a certificate","get a certificate","certificate after completing","do we get a certificate"])) {
      sub = "NI-1"; rationale = "General informational question about course completion; reply and close (NI-1).";
      suggestedReply = "Yes, a completion certificate is issued once all required modules and assessments are completed.";
    } else if (t.includes("ide") && loadSecs !== null && loadSecs <= 30) {
      sub = "NI-2"; rationale = `IDE launch time (${Math.round(loadSecs)}s) is within normal <=30s design threshold -> NI-2.`;
      suggestedReply = "An IDE launch time of up to ~30 seconds is expected normal behavior.";
    } else if (hasAny(t, ["reload","refresh"]) && idleMins !== null && idleMins >= 30) {
      sub = "NI-2"; rationale = `Workspace reload after ${Math.round(idleMins)}m inactivity is by design (>=30m rule) -> NI-2.`;
      suggestedReply = "Workspaces automatically reload after 30 minutes of inactivity by design. Please re-open your terminal session.";
    } else if (refPasses) {
      sub = "NI-2"; rationale = "Official/reference solution passes test cases; student code bug -> NI-2.";
      suggestedReply = "The reference solution passes all test cases; please review your logic for edge cases.";
    } else if (t.includes("server not started") && hasAny(t, ["didn't run","did not run","just clicked preview","without running","forgot to run"])) {
      sub = "NI-2"; rationale = "User missed starting the local server before opening Preview -> NI-2.";
      suggestedReply = "Please start the project server in the terminal first (e.g., npm start) before opening the Preview panel.";
    } else if (singleQ) {
      sub = "AQ-5"; rationale = "Error isolated to one coding question while all others submit fine -> AQ-5 (Subject Content Team).";
    } else if (hasAny(t, ["qa rating","reviewer was unfair","rating dispute"])) {
      sub = "RO-1"; rationale = "Instructor QA rating dispute routed to Instructor QA Team (RO-1).";
    } else if (hasAny(t, ["instructor hasn't turned up","instructor didn't turn up","instructor absent","instructor didn't show","instructor not joined"])) {
      sub = "RO-2"; rationale = "Instructor delivery/attendance issue routed to Academics Team (RO-2).";
    } else if (campusOnly) {
      sub = "RO-3"; rationale = "Issue isolated to campus Wi-Fi/network -> Campus IT Team (RO-3).";
    } else if (hasAny(t, ["move the","next semester","syllabus includes","no session on","add a topic","remove topic","syllabus gap","remove the"])) {
      sub = "CR-4"; rationale = "Curriculum change or syllabus gap request -> Initiatives (CR-4).";
      if (t.includes("lab machines")) { needsReview = true; confidence = 0.82; reviewFlag = "Secondary dependency: mentions lab machine readiness (Campus IT / RO-3)."; }
    } else if (hasAny(t, ["missed the mid-sem","missed exam","reschedule","re-attempt","reattempt"]) && !hasAny(t, ["auto-submitted","auto submitted","submitted on its own","closed suddenly"])) {
      sub = "RO-4"; rationale = "Exam reschedule or re-attempt request routed to Assessments Team (RO-4).";
    } else if (t.includes("self-learning") || t.includes("self learning")) {
      sub = "CR-5"; rationale = "Topic assigned as self-learning without notifying students (CR-5).";
    } else if (hasAny(t, ["no deck or video","no deck, video","no reading material","content not created","not created"])) {
      sub = "CR-1"; rationale = "Scheduled session is missing deck/video material (CR-1).";
    } else if ((t.includes("slide") || t.includes("deck")) && (hasAny(t, ["too much for one class","can't finish","cannot finish","won't finish","too long","slot","heavy"]) || (vidMins !== null && slides !== null))) {
      if (vidMins !== null && slides !== null && vidMins > 40 && slides > 60) {
        sub = "CR-2"; rationale = `Session exceeds both thresholds (${vidMins}m video >40m AND ${slides} slides >60) -> CR-2.`;
      } else {
        sub = "CR-3"; confidence = 0.78; needsReview = true;
        reviewFlag = `CR-2 requires BOTH video >40m AND deck >60 slides (observed video=${vidMins !== null ? vidMins + "m" : "unspecified"}, slides=${slides ?? "unspecified"}); routed to CR-3.`;
        rationale = "Deck size/pacing report fails strict CR-2 AND-gate -> CR-3 (flagged for review).";
      }
    } else if (hasAny(t, ["dark mode","more examples","felt short","too hard","feature request","can the ide have","can we get more","syntax theme"])) {
      sub = "CR-3";
      if (hasAny(t, ["ide","dark mode","editor","workspace"])) {
        isIdeFeature = true; rationale = "IDE feature enhancement request -> Initiatives, IDE Platform Team (CR-3).";
      } else {
        rationale = "Content/difficulty feedback or enhancement request -> Initiatives, Curriculum Team (CR-3).";
        if (t.includes("time wasn't enough") && t.includes("too hard")) { confidence = 0.85; reviewFlag = "Feedback mentions difficulty and time ('too hard' explicitly maps to CR-3)."; }
      }
    } else if (hasAny(t, ["questions instead of","timer is","opened to 1st-year","opened to","wrong cohort","by mistake","wrong schedule","marks wrong"])) {
      sub = "AQ-4"; rationale = "Quiz configuration (question count, timer, or cohort) misconfigured -> Content Ops Team (AQ-4).";
    } else if (hasAny(t, ["get help solution fails","reference solution also fails","test says wrong","correct answers are failing","correct query","only has inner join","test cases wrong","answer key"])) {
      sub = "AQ-1"; rationale = "Valid student/reference solution fails due to broken test cases or answer key (AQ-1).";
    } else if (hasAny(t, ["two correct options","both valid answers","expected output for","ambiguous","question text"])) {
      sub = "AQ-2"; rationale = "Question options or expected output specification is wrong/ambiguous (AQ-2).";
    } else if (hasAny(t, ["haven't learnt","haven't learned","not taught yet","next week's topic","hasn't been taught"])) {
      sub = "AQ-3"; rationale = "Practice/quiz asks a concept before it has been taught in sequence (AQ-3).";
    } else if (hasAny(t, ["request access","you need access","sign in with a different account","permission","can't open"])) {
      sub = "RA-1"; rationale = "Resource link blocked by permission/sign-in barrier -> Content Ops Team (RA-1).";
    } else if (hasAny(t, ["never plays","spinning circle","won't play","wrong video","attached video is about","audio goes out of sync","bad audio","no sound","no audio","audio missing","without sound","without audio","sound not working","audio not working","muted","bad picture","blurry video","video freezes","video is stuck","black screen","blank video"])) {
      sub = "RA-2"; rationale = "Video playback failure, wrong clip, or audio/picture defect -> Content Ops Team (RA-2).";
    } else if (hasAny(t, ["coming soon","unit not loaded","mapped to the wrong course"]) || /\blocked\b/.test(t)) {
      sub = "RA-3"; rationale = "Unit unavailable / 'Coming soon' or locked despite being taught -> Content Ops Team (RA-3).";
    } else if (hasAny(t, ["has been retired","model retired","outdated","output table","correct total is","worked solution","wrong code"])) {
      sub = "CA-2"; rationale = "Outdated/retired API model or wrong worked output in teaching material (CA-2).";
    } else if (hasAny(t, ["says lists are immutable","isn't that wrong","factual error","conceptual error"]) || (t.includes("slide") && t.includes("wrong") && !t.includes("typo"))) {
      sub = "CA-1"; rationale = "Conceptual/factual error in teaching slides or reading material (CA-1).";
    } else if (hasAny(t, ["typo","instead of","font","too small to read","formatting"])) {
      sub = "CA-3"; rationale = "Typo or slide display/font formatting issue (CA-3).";
    } else if (hasAny(t, ["confusing","couldn't follow","unclear","incomplete"])) {
      sub = "CA-4"; rationale = "Explanation is unclear or hard to follow (CA-4).";
    } else if (hasAny(t, ["submitted on its own","auto submitted","auto-submitted","submitted itself","submitted automatically","closed suddenly and showed 'submitted'","ended on its own","closed on its own"])) {
      sub = "AD-1"; rationale = "Quiz unexpectedly auto-submitted prior to timer expiry -> Learning Portal Team (AD-1).";
      if (t.includes("re-attempt") || t.includes("reattempt")) {
        needsReview = true; confidence = 0.86;
        reviewFlag = "Dual-intent: primary AD-1 platform defect, plus RO-4 re-attempt request for Assessments Team.";
      }
    } else if (hasAny(t, ["quiz won't start","can't join quiz","quiz won't submit"])) {
      sub = "AD-2"; rationale = "Quiz start/join/submit failure -> Learning Portal Team (AD-2).";
    } else if (hasAny(t, ["progress shows","quiz score shows","score shows 0","completed all the units","recorded wrong"])) {
      sub = "AD-3"; rationale = "Portal score or progress calculation mismatch -> Learning Portal Team (AD-3).";
    } else if (/\b(node|python|package|runtime|npm)\b.*(version|>=|unsupported|out of date|\b14\b)/.test(t) || hasAny(t, ["package version","python version","out of date"])) {
      sub = "ID-4"; rationale = "Outdated IDE runtime/package version (ID-4).";
    } else if (hasAny(t, ["reloading every few minutes","refreshes on its own","refreshes in the middle of typing","while i'm typing","while i'm writing code","reloaded while"])) {
      sub = "ID-2"; rationale = "Workspace reloads unexpectedly during active coding -> IDE Platform Team (ID-2).";
    } else if (hasAny(t, ["internal server error","502","500","evaluation pending","clicking run gives"])) {
      sub = "ID-3"; rationale = "Platform-level Run/Submit failure or stuck evaluation -> IDE Platform Team (ID-3).";
      if (t.includes("502") && t.includes("during lab")) reviewFlag = "Policy watch: 502 blocks lab but ID-3 has no P0 override (P1 by rule).";
    } else if (hasAny(t, ["ide won't open","workspace could not be created","ide took","slow to open","minutes to load"]) || (t.includes("ide") && loadSecs !== null && loadSecs > 30)) {
      sub = "ID-1"; rationale = "IDE fails to open or launch exceeds normal 30s threshold (ID-1).";
    } else {
      confidence = 0.55; needsReview = true;
      reviewFlag = "Low-confidence fallback classification; manual PM review recommended.";
      if (t.includes("quiz") || t.includes("exam") || t.includes("test")) sub = (t.includes("start") || t.includes("submit")) ? "AD-2" : "AQ-2";
      else if (t.includes("video") && hasAny(t, ["audio","sound","picture","screen","blurry","freez","play"])) sub = "RA-2";
      else if (t.includes("video") || t.includes("link") || t.includes("ppt") || t.includes("unit")) sub = "RA-1";
      else if (t.includes("ide") || t.includes("workspace") || t.includes("run")) sub = "ID-3";
      else if (t.includes("slide") || t.includes("reading")) sub = "CA-4";
      else sub = "CR-3";
      rationale = "Fallback keyword heuristic; flagged for human review.";
    }

    let learningImpact = "Minor";
    if (["NI-1","NI-2","RO-1","RO-2","RO-3","RO-4","CR-3","CR-4"].includes(sub)) learningImpact = "None";
    else if (["CA-3","CA-4"].includes(sub)) learningImpact = "Minor";
    else if (["ID-1","ID-2","ID-3","ID-4","RA-1","RA-3","CR-1","CR-2","AD-1","AD-2","AQ-4","AQ-5"].includes(sub)) {
      learningImpact = (t.includes("took almost 3 minutes") || t.includes("evaluation pending") || (sub === "ID-1" && loadSecs !== null && loadSecs < 300 && !t.includes("won't open"))) ? "Major" : "Blocks";
    } else if (sub === "CA-2") learningImpact = hasAny(t, ["retired","blocked","fails"]) ? "Blocks" : "Major";
    else if (sub === "RA-2") learningImpact = t.includes("transcript below the video is fine") ? "Minor" : (hasAny(t, ["for the first","from minute","out of sync"]) ? "Major" : "Blocks");
    else if (["CA-1","AQ-1","AQ-2","AQ-3","CR-5","AD-3"].includes(sub)) learningImpact = "Major";

    const studentOutcomes = ["AQ-1","AQ-2","AQ-4","AQ-5","AD-1","AD-2","AD-3"].includes(sub)
      || (sub === "CR-5" && t.includes("quiz"))
      || (sub === "ID-3" && hasAny(t, ["graded","assignment","submission","quiz"]));
    const liveClass = hasAny(t, ["lab","class is at","scheduled for monday","scheduled in class","taught it in class","for a 90-minute slot","we can't finish","cannot finish","classroom projector","lab is tomorrow"]) && !t.includes("practice");
    const classWideReach = hasAny(t, ["whole class","all students","entire class","nobody told us","class is at","scheduled for monday","scheduled in class","for a 90-minute slot","classroom projector","opened to 1st-year","taught it in class","attached video is about"]);
    const unreadable = hasAny(t, ["too small to read","cannot read","can't read","unreadable"]);
    const workaround = t.includes("transcript below the video is fine") || (t.includes("instead of") && t.includes("worked around")) || (sub === "CA-3" && t.includes("typo") && !unreadable);

    const clean = text.replace(/\s+/g, " ").replace(/^"|"$/g, "");
    const summary = clean.length <= 88 ? clean : clean.slice(0, 85).trim() + "...";

    return {
      sub_category: sub, is_ide_feature: isIdeFeature, learning_impact: learningImpact,
      student_outcomes: studentOutcomes, live_class: liveClass, class_wide_reach: classWideReach, workaround,
      cluster_key: buildClusterKey(course, university, text, sub),
      one_line_summary: summary, rationale, suggested_reply: suggestedReply,
      confidence, needs_review: needsReview, review_flag: reviewFlag,
    };
  }

  function triageBatch(issues) {
    const enriched = issues.map(row => ({ row, sig: detectSignals(row) }));
    const keys = enriched.map(e => e.sig.cluster_key);
    const tokSets = enriched.map(({ row }) => new Set(((row.raw_text || "").toLowerCase().match(/[a-z0-9]+/g) || []).filter(w => w.length > 3 && !STOPWORDS.has(w))));

    for (let i = 0; i < enriched.length; i++) {
      const subI = enriched[i].sig.sub_category;
      if (["NI-1","NI-2","RO-3"].includes(subI)) continue;
      const cI = slugify(enriched[i].row.course || "");
      for (let j = 0; j < i; j++) {
        if (enriched[j].sig.sub_category !== subI || slugify(enriched[j].row.course || "") !== cI || keys[i] === keys[j]) continue;
        const a = tokSets[i], b = tokSets[j];
        if (a.size >= 3 && b.size >= 3) {
          let inter = 0;
          a.forEach(x => { if (b.has(x)) inter++; });
          if (inter / (a.size + b.size - inter) >= 0.55) { keys[i] = keys[j]; break; }
        }
      }
    }

    const clusters = {};
    keys.forEach((k, idx) => { (clusters[k] = clusters[k] || []).push(idx); });
    const clusterIds = {};
    let dupCounter = 1;
    Object.keys(clusters).forEach(k => {
      clusterIds[k] = clusters[k].length > 1 ? `CLU-${String(dupCounter++).padStart(2, "0")}` : "-";
    });

    return enriched.map(({ row, sig }, idx) => {
      const sub = sig.sub_category;
      const meta = TAXONOMY[sub];
      const queue = getQueue(sub);
      const owner = getOwner(sub, sig.is_ide_feature);
      const ckey = keys[idx];
      const idxs = clusters[ckey];
      const unis = [...new Set(idxs.map(i => (enriched[i].row.university || "").trim()).filter(Boolean))].sort();

      let ptsLi = "", ptsSo = "", ptsLc = "", ptsRc = "", ptsWa = "", totalScore = "", priority = "-", deadline = "-", overrideApplied = "No", priorityReason = "";
      if (queue === "Resolution") {
        const clusterClassWide = idxs.some(i => enriched[i].sig.class_wide_reach);
        ptsLi = LI_PTS[sig.learning_impact] ?? 1;
        ptsSo = sig.student_outcomes ? 3 : 0;
        ptsLc = sig.live_class ? 2 : 0;
        ptsRc = computeReach(idxs.length, unis.length, clusterClassWide);
        ptsWa = sig.workaround ? -1 : 0;
        totalScore = ptsLi + ptsSo + ptsLc + ptsRc + ptsWa;
        const [bp, bdl] = scoreToPrio(totalScore);
        const ov = P0_OVERRIDE.has(sub);
        overrideApplied = ov ? "Yes" : "No";
        priority = ov ? "P0" : bp;
        deadline = ov ? "2 days" : bdl;
        priorityReason = formatPriorityReason(ptsLi, ptsSo, ptsLc, ptsRc, ptsWa, totalScore, priority, ov, idxs.length, unis.length, clusterClassWide);
      } else {
        deadline = queue === "Initiatives" ? "Monthly" : "-";
        priorityReason = queue === "Initiatives" ? "Initiatives list (no SLA deadline; planned monthly)."
          : queue === "Route out" ? `Routed out to ${owner} (no Resolution priority).`
          : "No action needed; close (reply if question or missed step).";
      }

      return {
        issue_id: row.issue_id || `NEW-${String(idx + 1).padStart(3, "0")}`,
        channel: row.channel || "", reported_at: row.reported_at || "",
        reporter_role: row.reporter_role || "", university: row.university || "",
        course: row.course || "", raw_text: row.raw_text || "",
        category: meta.category, sub_category: sub, queue, owner_team: owner,
        priority, deadline, override_applied: overrideApplied, total_score: totalScore,
        pts_learning_impact: ptsLi, pts_student_outcomes: ptsSo, pts_live_class: ptsLc,
        pts_reach: ptsRc, pts_workaround: ptsWa, priority_reason: priorityReason,
        cluster_id: clusterIds[ckey], cluster_size: idxs.length,
        cluster_universities: unis.join(", ") || "-",
        one_line_summary: sig.one_line_summary, rationale: sig.rationale,
        suggested_reply: sig.suggested_reply || "",
        confidence: Number(sig.confidence).toFixed(2),
        needs_review: sig.needs_review ? "Yes" : "No",
        review_flag: sig.review_flag || "",
        extraction_source: "deterministic-client",
      };
    });
  }

  function applyOverrideToItem(item, req) {
    const sub = req.sub_category;
    const meta = TAXONOMY[sub];
    const queue = getQueue(sub);
    const owner = getOwner(sub, req.is_ide_feature);
    const updated = { ...item, category: meta.category, sub_category: sub, queue, owner_team: owner };

    if (queue === "Resolution") {
      const unis = String(item.cluster_universities || "").split(",").map(s => s.trim()).filter(s => s && s !== "-");
      const size = Number(item.cluster_size || 1);
      const cw = Boolean(req.class_wide_reach);
      const ptsLi = LI_PTS[req.learning_impact] ?? 1;
      const ptsSo = req.student_outcomes ? 3 : 0;
      const ptsLc = req.live_class ? 2 : 0;
      const ptsRc = computeReach(size, unis.length, cw);
      const ptsWa = req.workaround ? -1 : 0;
      const total = ptsLi + ptsSo + ptsLc + ptsRc + ptsWa;
      const [bp, bdl] = scoreToPrio(total);
      const ov = P0_OVERRIDE.has(sub);
      const priority = ov ? "P0" : bp;
      Object.assign(updated, {
        pts_learning_impact: ptsLi, pts_student_outcomes: ptsSo, pts_live_class: ptsLc,
        pts_reach: ptsRc, pts_workaround: ptsWa, total_score: total,
        override_applied: ov ? "Yes" : "No", priority, deadline: ov ? "2 days" : bdl,
        priority_reason: formatPriorityReason(ptsLi, ptsSo, ptsLc, ptsRc, ptsWa, total, priority, ov, size, unis.length, cw),
      });
    } else {
      Object.assign(updated, {
        pts_learning_impact: "", pts_student_outcomes: "", pts_live_class: "",
        pts_reach: "", pts_workaround: "", total_score: "",
        override_applied: "No", priority: "-", deadline: queue === "Initiatives" ? "Monthly" : "-",
        priority_reason: queue === "Initiatives" ? "Initiatives list (no SLA deadline; planned monthly)."
          : queue === "Route out" ? `Routed out to ${owner} (no Resolution priority).`
          : "No action needed; close (reply if question or missed step).",
      });
    }
    if (req.one_line_summary) updated.one_line_summary = req.one_line_summary;
    if ("suggested_reply" in req) updated.suggested_reply = req.suggested_reply || "";
    updated.needs_review = "No";
    updated.extraction_source = "human-override";
    updated.review_flag = `Human-corrected${req.reviewer_note ? ": " + req.reviewer_note : ""}`;
    return updated;
  }

  function summarize(results) {
    const byQueue = {}, byCategory = {}, byPriority = {}, byOwner = {}, clusters = {};
    results.forEach(r => {
      byQueue[r.queue] = (byQueue[r.queue] || 0) + 1;
      byCategory[r.category] = (byCategory[r.category] || 0) + 1;
      byPriority[r.priority] = (byPriority[r.priority] || 0) + 1;
      byOwner[r.owner_team] = (byOwner[r.owner_team] || 0) + 1;
      if (r.cluster_id && r.cluster_id !== "-") {
        if (!clusters[r.cluster_id]) clusters[r.cluster_id] = [];
        clusters[r.cluster_id].push(r.issue_id);
      }
    });
    const p0Ordered = results
      .filter(r => r.queue === "Resolution" && r.priority === "P0")
      .sort((a, b) => Number(b.total_score) - Number(a.total_score));
    const flagged = results.filter(r => r.needs_review === "Yes" || r.review_flag);
    return { total_issues: results.length, by_queue: byQueue, by_category: byCategory, by_priority: byPriority, by_owner: byOwner, duplicate_clusters: clusters, p0_ordered: p0Ordered, flagged_for_review: flagged };
  }

  return { TAXONOMY, P0_OVERRIDE, triageBatch, applyOverrideToItem, summarize };
})();
