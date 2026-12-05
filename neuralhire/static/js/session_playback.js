(function () {
  var token = localStorage.getItem("nh_token");
  if (!token) {
    window.location.href = "/signin";
    return;
  }

  var qs = new URLSearchParams(window.location.search);
  var interviewId = qs.get("id");
  var turnCursor = 0;
  var eventCursor = 0;
  var autoPlay = true;
  var playbackTimer = null;
  var mergedEvents = [];

  var refs = {
    title: document.getElementById("sp-title"),
    subtitle: document.getElementById("sp-subtitle"),
    status: document.getElementById("sp-status"),
    timeRange: document.getElementById("sp-time-range"),
    finalScore: document.getElementById("sp-final-score"),
    knowledgeScore: document.getElementById("sp-knowledge-score"),
    faceScore: document.getElementById("sp-face-score"),
    voiceScore: document.getElementById("sp-voice-score"),
    identityScore: document.getElementById("sp-identity-score"),
    turns: document.getElementById("sp-turns"),
    events: document.getElementById("sp-events"),
    progress: document.getElementById("sp-track-progress"),
    timelineCount: document.getElementById("sp-timeline-count"),
    questionCount: document.getElementById("sp-question-count"),
    playToggle: document.getElementById("sp-play-toggle")
  };

  function fmtDate(raw) {
    if (!raw) return "--";
    var d = new Date(raw);
    if (Number.isNaN(d.getTime())) return "--";
    return d.toLocaleString();
  }

  function asPct(value) {
    if (value === null || value === undefined || value === "") return "--";
    return String(Math.round(Number(value))) + "%";
  }

  function safeText(value, fallback) {
    if (value === null || value === undefined || value === "") return fallback || "--";
    return String(value);
  }

  function normalizeEvents(faceTimeline, voiceResults) {
    var faceEvents = (faceTimeline || []).map(function (item) {
      return {
        type: "face",
        ts: item.timestamp || item.created_at || item.updated_at || null,
        dominant: item.dominant_emotion || "unknown",
        payload: item
      };
    });
    var voiceEvents = (voiceResults || []).map(function (item) {
      return {
        type: "voice",
        ts: item.timestamp || item.created_at || item.updated_at || null,
        dominant: item.predicted_emotion || "unknown",
        payload: item
      };
    });
    var all = faceEvents.concat(voiceEvents);
    all.sort(function (a, b) {
      var ta = a.ts ? new Date(a.ts).getTime() : 0;
      var tb = b.ts ? new Date(b.ts).getTime() : 0;
      return ta - tb;
    });
    return all;
  }

  function renderTurns(turns) {
    if (!turns.length) {
      refs.turns.innerHTML = '<div class="sp-empty">No question turns available for this session yet.</div>';
      return;
    }
    refs.turns.innerHTML = turns.map(function (t, idx) {
      var transcript = safeText(t.transcript, "Transcript unavailable.");
      var score = t.knowledge_score !== null && t.knowledge_score !== undefined ? t.knowledge_score : "--";
      return [
        '<article class="sp-turn" data-turn-idx="', idx, '">',
          '<div class="sp-turn-head">',
            '<p class="sp-turn-q">Q', (idx + 1), ". ", safeText(t.question, "Question unavailable"), '</p>',
            '<span class="sp-turn-score">', score, '/100</span>',
          "</div>",
          '<p class="sp-turn-transcript">', transcript, "</p>",
        "</article>"
      ].join("");
    }).join("");
  }

  function renderEvents(events) {
    if (!events.length) {
      refs.events.innerHTML = '<div class="sp-empty">No FER/SER timeline points were recorded.</div>';
      return;
    }
    refs.events.innerHTML = events.map(function (evt, idx) {
      var mediaHtml = "";
      if (evt.type === "face" && evt.payload.image_url) {
        mediaHtml = '<div style="margin-top:6px"><img src="' + evt.payload.image_url + '" alt="Face frame" style="width:120px;height:88px;object-fit:cover;border-radius:8px;border:1px solid var(--sp-border-strong)" /></div>';
      }
      if (evt.type === "voice") {
        var img = evt.payload.signal_image_url ? '<img src="' + evt.payload.signal_image_url + '" alt="Voice signal image" style="width:160px;height:80px;object-fit:cover;border-radius:8px;border:1px solid var(--sp-border-strong)" />' : "";
        var aud = evt.payload.audio_url ? '<audio controls preload="none" style="width:160px;height:28px;margin-top:6px"><source src="' + evt.payload.audio_url + '" type="audio/webm" /></audio>' : "";
        if (img || aud) mediaHtml = '<div style="margin-top:6px">' + img + aud + '</div>';
      }
      var meta = evt.type === "face"
        ? "Dominant emotion: " + safeText(evt.dominant, "unknown")
        : "Predicted voice emotion: " + safeText(evt.dominant, "unknown") + " | confidence " + Number(evt.payload.confidence || 0).toFixed(2);
      return [
        '<article class="sp-event" data-event-idx="', idx, '">',
          '<span class="sp-event-dot ', evt.type, '"></span>',
          "<div>",
            '<p class="sp-event-title">', evt.type === "face" ? "Face Signal" : "Voice Signal", " · ", fmtDate(evt.ts), "</p>",
            '<p class="sp-event-meta">', meta, "</p>",
            mediaHtml,
          "</div>",
        "</article>"
      ].join("");
    }).join("");
  }

  function setActiveTurn(idx) {
    var nodes = refs.turns.querySelectorAll(".sp-turn");
    nodes.forEach(function (n) { n.classList.remove("active"); });
    if (!nodes.length) return;
    var next = nodes[Math.max(0, Math.min(idx, nodes.length - 1))];
    next.classList.add("active");
    next.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }

  function setActiveEvent(idx) {
    var nodes = refs.events.querySelectorAll(".sp-event");
    nodes.forEach(function (n) { n.classList.remove("active"); });
    if (!nodes.length) {
      refs.progress.style.width = "0%";
      return;
    }
    var bounded = Math.max(0, Math.min(idx, nodes.length - 1));
    var next = nodes[bounded];
    next.classList.add("active");
    next.scrollIntoView({ block: "nearest", behavior: "smooth" });
    refs.progress.style.width = String(((bounded + 1) / nodes.length) * 100) + "%";
  }

  function startAutoPlayback(turnCount) {
    if (playbackTimer) window.clearInterval(playbackTimer);
    playbackTimer = window.setInterval(function () {
      if (!autoPlay) return;
      if (turnCount > 0) {
        turnCursor = (turnCursor + 1) % turnCount;
        setActiveTurn(turnCursor);
      }
      if (mergedEvents.length > 0) {
        eventCursor = (eventCursor + 1) % mergedEvents.length;
        setActiveEvent(eventCursor);
      }
    }, 2300);
  }

  function wirePlayToggle() {
    refs.playToggle.addEventListener("click", function () {
      autoPlay = !autoPlay;
      refs.playToggle.textContent = autoPlay ? "Pause Animation" : "Resume Animation";
    });
  }

  async function loadPlayback() {
    if (!interviewId) {
      refs.title.textContent = "Session id missing";
      refs.subtitle.textContent = "Open playback from Dashboard via the Playback button.";
      refs.status.textContent = "Missing interview id";
      return;
    }

    try {
      var res = await fetch("/api/v1/dashboard/interviewees/" + encodeURIComponent(interviewId) + "/playback", {
        headers: { "Authorization": "Bearer " + token }
      });

      if (res.status === 401) {
        localStorage.removeItem("nh_token");
        window.location.href = "/signin";
        return;
      }

      if (!res.ok) {
        refs.title.textContent = "Unable to load playback";
        refs.subtitle.textContent = "The session could not be fetched.";
        refs.status.textContent = "Request failed";
        return;
      }

      var data = await res.json();
      var p = data.playback || {};
      var report = p.score_report || {};
      var turns = report.per_answer_breakdown || p.session_answers || [];
      var faceTimeline = (((p.emotion_data || {}).timeline) || []);
      var voiceResults = (((p.voice_data || {}).ser_results) || []);
      mergedEvents = normalizeEvents(faceTimeline, voiceResults);

      refs.title.textContent = safeText(p.name, "Candidate") + " · Session Playback";
      refs.subtitle.textContent = safeText(p.email, "email unavailable");
      refs.status.textContent = safeText(p.status, "unknown").replace(/_/g, " ");
      refs.timeRange.textContent = fmtDate(p.started_at || p.created_at) + "  →  " + fmtDate(p.completed_at || p.updated_at);

      refs.finalScore.textContent = asPct(report.final_score);
      refs.knowledgeScore.textContent = asPct(report.knowledge_score);
      refs.faceScore.textContent = asPct(report.face_engagement_score);
      refs.voiceScore.textContent = asPct(report.voice_emotion_score);
      var identity = report.identity_report || p.face_match || {};
      if (refs.identityScore) {
        refs.identityScore.textContent = asPct(
          identity.avg_match_pct != null ? identity.avg_match_pct : identity.latest_match_pct
        );
      }

      refs.timelineCount.textContent = String(mergedEvents.length) + " points";
      refs.questionCount.textContent = String(turns.length) + " turns";

      renderTurns(turns);
      renderEvents(mergedEvents);

      setActiveTurn(0);
      setActiveEvent(0);
      startAutoPlayback(turns.length);
    } catch (err) {
      refs.title.textContent = "Playback load error";
      refs.subtitle.textContent = "Please try again.";
      refs.status.textContent = "Network error";
      console.error("[NeuralHire] session playback load error:", err);
    }
  }

  wirePlayToggle();
  loadPlayback();
})();
