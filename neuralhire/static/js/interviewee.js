(() => {
  const token = window.location.pathname.split("/").pop();
  const cameraEl = document.getElementById("camera");
  const candidateLabel = document.getElementById("candidateLabel");
  const qIndex = document.getElementById("qIndex");
  const qTotal = document.getElementById("qTotal");
  const questionText = document.getElementById("questionText");
  const answerInput = document.getElementById("answerInput");
  const submitBtn = document.getElementById("submitBtn");
  const doneSpeakBtn = document.getElementById("doneSpeakBtn");
  const speakBtn = document.getElementById("speakBtn");
  const micBtn = document.getElementById("micBtn");
  const faceMetric = document.getElementById("faceMetric");
  const voiceMetric = document.getElementById("voiceMetric");
  const statusBar = document.getElementById("statusBar");
  const proctorBanner = document.getElementById("proctorBanner");

  let currentQuestion = "";
  let mediaRecorder = null;
  let recordingChunks = [];
  let micStream = null;
  let answerStartedAt = 0;
  let answering = false;
  let audioCtx = null;
  let analyser = null;
  let silenceInterval = null;
  let faceFrameInterval = null;
  const SILENCE_STOP_MS = 1600;
  const MAX_ANSWER_MS = 45000;
  const HINT_AFTER_MS = 8000;
  let voiceThreshold = 0.02;
  let lastVoiceMs = Date.now();
  let hasSpokenInCurrentAnswer = false;
  let interviewActive = false;
  let tabLeaveCount = 0;
  let lastProctorSentAt = 0;
  let emptyListenRetries = 0;
  let forceStopRequested = false;

  const setStatus = (txt) => { statusBar.textContent = txt; };
  const parseJsonSafe = async (res) => {
    const raw = await res.text();
    try {
      return JSON.parse(raw);
    } catch (_) {
      return { success: false, detail: raw || `HTTP ${res.status}` };
    }
  };
  const speakQuestion = async (text) => {
    if (!text) return;
    let played = false;
    try {
      setStatus("AI interviewer is speaking...");
      const res = await fetch(`/api/v1/interview/${token}/tts`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text }),
      });
      if (!res.ok) {
        const err = await parseJsonSafe(res);
        throw new Error(err.detail || "TTS failed");
      }
      const blob = await res.blob();
      if (!blob || blob.size < 100) {
        throw new Error("Empty TTS audio from server");
      }
      const url = URL.createObjectURL(blob);
      const audio = new Audio(url);
      audio.preload = "auto";
      // Resume AudioContext if browser suspended it (common after permissions).
      if (audioCtx && audioCtx.state === "suspended") {
        try { await audioCtx.resume(); } catch (_) {}
      }
      await new Promise((resolve, reject) => {
        audio.onended = () => {
          URL.revokeObjectURL(url);
          resolve();
        };
        audio.onerror = () => {
          URL.revokeObjectURL(url);
          reject(new Error("Audio playback failed"));
        };
        audio.play().then(() => { played = true; }).catch(reject);
      });
      setStatus("Your turn. Speak now...");
    } catch (e) {
      const msg = e && e.name === "NotAllowedError"
        ? "Browser blocked autoplay. Click Start again or allow sound for this site."
        : (e.message || "TTS unavailable.");
      setStatus(msg);
      console.warn("[TTS]", e);
    }
    // Always continue the interview even if TTS fails.
    if (!answering) {
      await startAnswerLoop();
    }
  };

  function showProctorBanner(count) {
    if (!proctorBanner) return;
    proctorBanner.textContent = `Warning: you left this interview tab/window (${count} time${count === 1 ? "" : "s"}). This is recorded for the recruiter.`;
    proctorBanner.classList.add("show");
  }

  async function reportProctorEvent(eventType, detail) {
    if (!interviewActive) return;
    const now = Date.now();
    // Debounce rapid blur/visibility pairs from the same leave.
    if (now - lastProctorSentAt < 1500) return;
    lastProctorSentAt = now;
    try {
      const res = await fetch(`/api/v1/interview/${token}/proctor`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ event_type: eventType, detail: detail || "" }),
        keepalive: true,
      });
      const data = await parseJsonSafe(res);
      if (res.ok && data.recorded) {
        tabLeaveCount = Number(data.tab_leave_count || tabLeaveCount + 1);
        showProctorBanner(tabLeaveCount);
      }
    } catch (_) {
      tabLeaveCount += 1;
      showProctorBanner(tabLeaveCount);
    }
  }

  function setupProctoring() {
    const onLeave = (type, detail) => {
      if (!interviewActive) return;
      reportProctorEvent(type, detail);
    };

    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "hidden") {
        onLeave("visibility_hidden", "Tab or window became hidden");
      }
    });

    window.addEventListener("pagehide", () => {
      onLeave("page_hide", "Page hide / navigate away");
    });

    window.addEventListener("beforeunload", (e) => {
      if (!interviewActive) return;
      e.preventDefault();
      e.returnValue = "Your interview is still in progress. Leaving will be recorded.";
      return e.returnValue;
    });

    // Best-effort lock: block common open-new-tab shortcuts where possible.
    window.addEventListener("keydown", (e) => {
      if (!interviewActive) return;
      const key = (e.key || "").toLowerCase();
      const block =
        (e.ctrlKey || e.metaKey) && ["t", "n", "w"].includes(key);
      if (block || key === "f5" || (e.altKey && key === "tab")) {
        e.preventDefault();
        setStatus("Stay on this interview page. Leaving is reported to the recruiter.");
      }
    });
  }

  async function startInterview() {
    const res = await fetch(`/api/v1/interview/${token}/start`, { method: "POST" });
    const data = await parseJsonSafe(res);
    if (!res.ok || !data.success) throw new Error(data.detail || "Failed to start interview");
    interviewActive = true;
    setupProctoring();
    candidateLabel.textContent = `Candidate: ${data.candidate_name || "Interviewee"}`;
    qIndex.textContent = `Question ${data.question_index + 1}`;
    qTotal.textContent = `/ ${data.total_questions}`;
    currentQuestion = data.question || "";
    questionText.textContent = currentQuestion;
    await speakQuestion(data.question);
  }

  async function submitTranscript(transcript) {
    try {
      const res = await fetch(`/api/v1/interview/${token}/answer`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ answer: transcript }),
      });
      const data = await parseJsonSafe(res);
      if (!res.ok || !data.success) throw new Error(data.detail || "Answer submission failed");

      if (data.retry_required) {
        setStatus(data.retry_message || "Could not understand clearly. Please answer again.");
        if (data.question) {
          currentQuestion = data.question;
          questionText.textContent = currentQuestion;
        }
        await speakQuestion(data.retry_message || "I could not understand clearly. Please answer again.");
        return;
      }

      if (data.completed) {
        interviewActive = false;
        qIndex.textContent = "Completed";
        questionText.textContent = "Interview completed. Thank you.";
        answerInput.value = "";
        answerInput.disabled = true;
        submitBtn.disabled = true;
        micBtn.disabled = true;
        speakBtn.disabled = true;
        setStatus("Interview completed successfully.");
        stopFaceFrameStream();
        await speakQuestion("Thank you. Your interview is now completed.");
        setTimeout(shutdownInterviewScreen, 1200);
        return;
      }

      qIndex.textContent = `Question ${data.question_index + 1}`;
      qTotal.textContent = `/ ${data.total_questions}`;
      currentQuestion = data.question || "";
      questionText.textContent = currentQuestion;
      answerInput.value = "";
      await speakQuestion(data.question);
    } catch (err) {
      setStatus(err.message);
    }
  }

  async function initCamera() {
    if (!navigator.mediaDevices?.getUserMedia) {
      throw new Error("Camera unavailable. Use HTTPS Chrome/Safari and allow camera permission.");
    }
    // Mobile: prefer front camera; fall back to any camera.
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: "user" }, width: { ideal: 640 }, height: { ideal: 480 } },
        audio: false,
      });
    } catch (_) {
      stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
    }
    cameraEl.setAttribute("playsinline", "true");
    cameraEl.setAttribute("autoplay", "true");
    cameraEl.muted = true;
    cameraEl.srcObject = stream;
    try { await cameraEl.play(); } catch (_) {}
    faceMetric.textContent = "Streaming";
  }

  function startFaceFrameStream() {
    const canvas = document.createElement("canvas");
    canvas.width = 320;
    canvas.height = 240;
    const ctx = canvas.getContext("2d");
    faceFrameInterval = setInterval(async () => {
      if (!cameraEl.videoWidth || !ctx) return;
      ctx.drawImage(cameraEl, 0, 0, canvas.width, canvas.height);
      const frame = canvas.toDataURL("image/jpeg", 0.65);
      try {
        await fetch(`/api/v1/interview/${token}/face-frame`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ frame }),
        });
      } catch (_) {
        // ignore frame upload blips
      }
    }, 500);
  }

  function stopFaceFrameStream() {
    if (faceFrameInterval) {
      clearInterval(faceFrameInterval);
      faceFrameInterval = null;
    }
  }

  function shutdownInterviewScreen() {
    interviewActive = false;
    stopFaceFrameStream();
    if (silenceInterval) {
      clearInterval(silenceInterval);
      silenceInterval = null;
    }
    if (micStream) micStream.getTracks().forEach((t) => t.stop());
    if (cameraEl && cameraEl.srcObject) {
      cameraEl.srcObject.getTracks().forEach((t) => t.stop());
      cameraEl.srcObject = null;
    }
    if (audioCtx && audioCtx.state !== "closed") audioCtx.close().catch(() => {});
    const leaveNote = tabLeaveCount > 0
      ? `<p style="opacity:0.75;margin-top:10px;font-size:13px;">Tab leaves recorded during session: ${tabLeaveCount}</p>`
      : "";
    document.body.innerHTML = `<div style="min-height:100vh;display:flex;align-items:center;justify-content:center;background:#050507;color:#f5f5f7;font-family:DM Sans,sans-serif;"><div style="text-align:center;max-width:560px;padding:24px;"><h2 style="font-family:Syne,sans-serif;margin-bottom:10px;">Interview Completed</h2><p style="opacity:0.85;">Your session is now closed. You can safely close this page.</p>${leaveNote}</div></div>`;
  }

  function pickRecorderMime() {
    if (typeof MediaRecorder === "undefined") return "";
    const candidates = [
      "audio/webm;codecs=opus",
      "audio/webm",
      "audio/mp4",
      "audio/aac",
      "audio/ogg;codecs=opus",
    ];
    for (const type of candidates) {
      try {
        if (MediaRecorder.isTypeSupported(type)) return type;
      } catch (_) {}
    }
    return "";
  }

  function recorderFileMeta(mime) {
    if ((mime || "").includes("mp4") || (mime || "").includes("aac")) {
      return { filename: "answer.mp4", mime: mime || "audio/mp4" };
    }
    if ((mime || "").includes("ogg")) {
      return { filename: "answer.ogg", mime: mime || "audio/ogg" };
    }
    return { filename: "answer.webm", mime: mime || "audio/webm" };
  }

  let recorderMime = "";

  async function sendAudioForTranscription(blob) {
    const meta = recorderFileMeta(blob.type || recorderMime);
    const form = new FormData();
    form.append("audio", blob, meta.filename);
    const res = await fetch(`/api/v1/interview/${token}/stt`, {
      method: "POST",
      body: form,
    });
    const data = await parseJsonSafe(res);
    if (!res.ok || !data.success) throw new Error(data.detail || "Transcription failed");
    return (data.text || "").trim();
  }

  async function initAudio() {
    if (!navigator.mediaDevices?.getUserMedia) {
      throw new Error("Microphone unavailable. Allow mic permission (Windows/iOS settings).");
    }
    // Explicit echoCancellation helps when TTS plays through speakers.
    try {
      micStream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });
    } catch (_) {
      micStream = await navigator.mediaDevices.getUserMedia({ audio: true });
    }

    recorderMime = pickRecorderMime();
    try {
      mediaRecorder = recorderMime
        ? new MediaRecorder(micStream, { mimeType: recorderMime })
        : new MediaRecorder(micStream);
      recorderMime = mediaRecorder.mimeType || recorderMime;
    } catch (e) {
      throw new Error("This browser cannot record microphone audio. Try Chrome on Android or Safari on iOS.");
    }

    const AC = window.AudioContext || window.webkitAudioContext;
    audioCtx = new AC();
    const source = audioCtx.createMediaStreamSource(micStream);
    analyser = audioCtx.createAnalyser();
    analyser.fftSize = 2048;
    source.connect(analyser);

    mediaRecorder.ondataavailable = (evt) => {
      if (evt.data && evt.data.size > 0) recordingChunks.push(evt.data);
    };
  }

  function currentVoiceLevel() {
    if (!analyser) return 0;
    const data = new Uint8Array(analyser.fftSize);
    analyser.getByteTimeDomainData(data);
    let sum = 0;
    for (let i = 0; i < data.length; i += 1) {
      const centered = (data[i] - 128) / 128;
      sum += centered * centered;
    }
    return Math.sqrt(sum / data.length);
  }

  function setListeningUi(isOn) {
    if (micBtn) {
      micBtn.dataset.state = isOn ? "on" : "off";
      micBtn.textContent = isOn ? "Listening..." : "Recording Off";
    }
    if (doneSpeakBtn) doneSpeakBtn.disabled = !isOn;
  }

  async function startAnswerLoop() {
    if (!mediaRecorder || answering) return;
    answering = true;
    forceStopRequested = false;
    answerStartedAt = Date.now();
    lastVoiceMs = Date.now();
    hasSpokenInCurrentAnswer = false;
    recordingChunks = [];
    setListeningUi(true);
    setStatus("Listening... Speak your answer clearly, then pause or click I'm done speaking.");
    try {
      mediaRecorder.start(250);
    } catch (_) {
      mediaRecorder.start();
    }

    silenceInterval = setInterval(async () => {
      const level = currentVoiceLevel();
      voiceMetric.textContent = level.toFixed(2);
      // Soft threshold: treat clearly louder spikes as speech.
      if (level > voiceThreshold) {
        hasSpokenInCurrentAnswer = true;
        lastVoiceMs = Date.now();
      }
      const silenceElapsed = Date.now() - lastVoiceMs;
      const totalElapsed = Date.now() - answerStartedAt;
      if (!hasSpokenInCurrentAnswer && totalElapsed >= HINT_AFTER_MS && totalElapsed < HINT_AFTER_MS + 300) {
        setStatus(`Still listening (voice ${level.toFixed(2)} / need ~${voiceThreshold.toFixed(2)}). Speak louder or click I'm done speaking / type your answer.`);
      }
      const shouldStopForSilence = hasSpokenInCurrentAnswer && silenceElapsed >= SILENCE_STOP_MS;
      const shouldStopForTimeout = totalElapsed >= MAX_ANSWER_MS;
      if (shouldStopForSilence || shouldStopForTimeout || forceStopRequested) {
        clearInterval(silenceInterval);
        silenceInterval = null;
        await stopAnswerLoopAndSubmit();
      }
    }, 200);
  }

  async function stopAnswerLoopAndSubmit() {
    if (!answering) return;
    answering = false;
    setListeningUi(false);
    if (mediaRecorder && mediaRecorder.state === "recording") {
      await new Promise((resolve) => {
        mediaRecorder.onstop = () => resolve();
        mediaRecorder.stop();
      });
    }
    const meta = recorderFileMeta(recorderMime);
    const blob = new Blob(recordingChunks, { type: meta.mime });
    recordingChunks = [];

    // Manual stop with almost no audio → ask them to type instead of infinite listen loop.
    if ((!hasSpokenInCurrentAnswer || blob.size < 2500) && !forceStopRequested) {
      emptyListenRetries += 1;
      if (emptyListenRetries >= 2) {
        setStatus("Could not catch speech. Type your answer below and click Submit typed answer.");
        return;
      }
      setStatus("No clear speech detected. Please speak again, or type your answer.");
      await startAnswerLoop();
      return;
    }

    if (blob.size < 2500) {
      setStatus("Recording too short. Type your answer and click Submit typed answer.");
      return;
    }

    try {
      setStatus("Transcribing...");
      const transcript = await sendAudioForTranscription(blob);
      answerInput.value = transcript;
      const wordCount = transcript.split(/\s+/).filter(Boolean).length;
      if (!transcript || wordCount < 2) {
        emptyListenRetries += 1;
        setStatus("Transcript too short. Speak again, or type your answer and submit.");
        if (emptyListenRetries < 2) await startAnswerLoop();
        return;
      }
      emptyListenRetries = 0;
      setStatus("Grading and preparing next question...");
      await submitTranscript(transcript);
    } catch (err) {
      setStatus(err.message || "Transcription failed. You can type your answer and submit.");
    }
  }

  async function submitTypedAnswer() {
    const transcript = (answerInput.value || "").trim();
    const wordCount = transcript.split(/\s+/).filter(Boolean).length;
    if (wordCount < 2) {
      setStatus("Type at least a short answer, then click Submit typed answer.");
      return;
    }
    // Stop mic loop if still listening.
    forceStopRequested = true;
    if (silenceInterval) {
      clearInterval(silenceInterval);
      silenceInterval = null;
    }
    if (answering && mediaRecorder && mediaRecorder.state === "recording") {
      answering = false;
      setListeningUi(false);
      try { mediaRecorder.stop(); } catch (_) {}
    }
    emptyListenRetries = 0;
    setStatus("Grading and preparing next question...");
    await submitTranscript(transcript);
  }

  async function bootFromUserClick() {
    const startBtn = document.getElementById("startInterviewBtn");
    const startGate = document.getElementById("startGate");
    if (startBtn) startBtn.disabled = true;
    try {
      setStatus("Requesting camera and microphone...");
      // Must run inside a click handler so browser allows audio.play() for TTS.
      await initCamera();
      await initAudio();
      if (audioCtx && audioCtx.state === "suspended") {
        await audioCtx.resume();
      }

      // Quick ambient-noise calibration so we don't treat room noise as speech.
      const noiseSamples = [];
      const noiseStart = Date.now();
      while (Date.now() - noiseStart < 1000) {
        noiseSamples.push(currentVoiceLevel());
        // eslint-disable-next-line no-await-in-loop
        await new Promise((r) => setTimeout(r, 50));
      }
      const avgNoise = noiseSamples.length
        ? noiseSamples.reduce((a, b) => a + b, 0) / noiseSamples.length
        : 0.01;
      // Keep threshold sensitive enough for normal speech; cap so quiet mics still work.
      voiceThreshold = Math.min(0.045, Math.max(0.015, avgNoise * 2.0));

      if (startGate) startGate.classList.add("hidden");
      await startInterview();
      startFaceFrameStream();
    } catch (err) {
      setStatus(`Failed to initialize interview: ${err.message}`);
      if (startBtn) startBtn.disabled = false;
    }
  }

  if (doneSpeakBtn) {
    doneSpeakBtn.addEventListener("click", () => {
      if (!answering) {
        setStatus("Not listening right now. Wait for the question, then speak or type.");
        return;
      }
      forceStopRequested = true;
      setStatus("Stopping mic and processing your answer...");
    });
  }
  if (submitBtn) {
    submitBtn.addEventListener("click", () => {
      submitTypedAnswer().catch((e) => setStatus(e.message || "Submit failed"));
    });
  }

  const startBtn = document.getElementById("startInterviewBtn");
  if (startBtn) {
    startBtn.addEventListener("click", bootFromUserClick);
  } else {
    // Fallback if markup is old/cached without the Start button.
    bootFromUserClick();
  }
})();
