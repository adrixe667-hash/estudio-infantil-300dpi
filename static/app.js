/* Estudio Infantil 300 DPI — Controlador local (100% sin APIs externas) */

(() => {
  "use strict";

  const ASPECT_5_6 = 5 / 6;

  const state = {
    step: "capture",
    engine: "browser",
    timerSec: 3,
    burstMode: "sharpest",
    ringLight: false,
    cameraReady: false,
    capturing: false,
    mediaStream: null,
    darkMonitorTimer: null,
    cameraOpId: 0,

    sessionId: null,
    sourceWidth: 0,
    sourceHeight: 0,
    sourceImageEl: null,
    previewObjectUrl: null,
    sheetObjectUrl: null,
    previewAbortCtrl: null,
    previewDebounceId: null,
    exportMeta: null,

    edit: {
      zoom: 1.0,
      offset_x: 0.0,
      offset_y: 0.0,
      rotate_deg: 0.0,
      flip_horizontal: false,
      temperature: 0.0,
      brightness: 0.0,
      contrast: 0.0,
      sharpness: 15.0,
      white_bg: false,
      edge_softness: 0.5,
    },
  };

  const el = {
    navCapture: document.getElementById("navCapture"),
    navEdit: document.getElementById("navEdit"),
    navExport: document.getElementById("navExport"),
    viewCapture: document.getElementById("viewCapture"),
    viewEdit: document.getElementById("viewEdit"),
    viewExport: document.getElementById("viewExport"),
    camResBadge: document.getElementById("camResBadge"),
    btnRingLight: document.getElementById("btnRingLight"),
    ringlightBanner: document.getElementById("ringlightBanner"),
    btnFullscreen: document.getElementById("btnFullscreen"),
    btnExitRingLight: document.getElementById("btnExitRingLight"),

    viewfinderStage: document.getElementById("viewfinderStage"),
    webcamVideo: document.getElementById("webcamVideo"),
    dshowStreamImg: document.getElementById("dshowStreamImg"),
    liveGuideLayer: document.getElementById("liveGuideLayer"),
    countdownOverlay: document.getElementById("countdownOverlay"),
    countdownNumber: document.getElementById("countdownNumber"),
    countdownSub: document.getElementById("countdownSub"),
    darkWarning: document.getElementById("darkWarning"),
    darkWarningText: document.getElementById("darkWarningText"),
    btnSwitchToDshowWarn: document.getElementById("btnSwitchToDshowWarn"),
    btnUploadFromWarn: document.getElementById("btnUploadFromWarn"),
    cameraPlaceholder: document.getElementById("cameraPlaceholder"),
    placeholderTitle: document.getElementById("placeholderTitle"),
    placeholderDesc: document.getElementById("placeholderDesc"),
    btnRetryCamera: document.getElementById("btnRetryCamera"),
    btnTryDshow: document.getElementById("btnTryDshow"),

    btnShutter: document.getElementById("btnShutter"),
    shutterLabel: document.getElementById("shutterLabel"),
    btnUploadQuick: document.getElementById("btnUploadQuick"),
    engBrowser: document.getElementById("engBrowser"),
    engDshow: document.getElementById("engDshow"),
    chkSaveUnmirrored: document.getElementById("chkSaveUnmirrored"),
    chkPreviewMirror: document.getElementById("chkPreviewMirror"),
    chkShowLiveGuide: document.getElementById("chkShowLiveGuide"),
    uploadDropzone: document.getElementById("uploadDropzone"),
    fileInput: document.getElementById("fileInput"),

    burstTelemetry: document.getElementById("burstTelemetry"),
    chkEditGuide: document.getElementById("chkEditGuide"),
    editGuideSvg: document.getElementById("editGuideSvg"),
    btnCompareOriginal: document.getElementById("btnCompareOriginal"),
    cropViewport: document.getElementById("cropViewport"),
    cropCanvas: document.getElementById("cropCanvas"),
    processedPreviewImg: document.getElementById("processedPreviewImg"),
    processingBadge: document.getElementById("processingBadge"),

    btnResetCrop: document.getElementById("btnResetCrop"),
    btnResetAdjust: document.getElementById("btnResetAdjust"),
    sldZoom: document.getElementById("sldZoom"),
    valZoom: document.getElementById("valZoom"),
    sldRotate: document.getElementById("sldRotate"),
    valRotate: document.getElementById("valRotate"),
    btnFlipEdit: document.getElementById("btnFlipEdit"),
    btnRetake: document.getElementById("btnRetake"),
    sldTemp: document.getElementById("sldTemp"),
    valTemp: document.getElementById("valTemp"),
    btnAutoWB: document.getElementById("btnAutoWB"),
    sldBrightness: document.getElementById("sldBrightness"),
    valBrightness: document.getElementById("valBrightness"),
    sldContrast: document.getElementById("sldContrast"),
    valContrast: document.getElementById("valContrast"),
    sldSharpness: document.getElementById("sldSharpness"),
    valSharpness: document.getElementById("valSharpness"),
    chkWhiteBg: document.getElementById("chkWhiteBg"),
    edgeSoftnessWrap: document.getElementById("edgeSoftnessWrap"),
    sldEdgeSoftness: document.getElementById("sldEdgeSoftness"),
    valEdgeSoftness: document.getElementById("valEdgeSoftness"),
    btnGoToExport: document.getElementById("btnGoToExport"),

    btnBackToEdit: document.getElementById("btnBackToEdit"),
    sheetPreviewImg: document.getElementById("sheetPreviewImg"),
    btnDownloadSheet: document.getElementById("btnDownloadSheet"),
    btnDownloadIndividual: document.getElementById("btnDownloadIndividual"),
    btnOpenExportsDir: document.getElementById("btnOpenExportsDir"),
    exportStatus: document.getElementById("exportStatus"),
    toast: document.getElementById("toast"),
  };

  let toastTimer = null;
  function showToast(message, durationMs = 3200) {
    el.toast.textContent = message;
    el.toast.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.toast.hidden = true; }, durationMs);
  }

  function clamp(val, min, max) {
    return Math.min(max, Math.max(min, val));
  }

  function playTone(freq = 880, durationMs = 70) {
    try {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtx) return;
      const ctx = new AudioCtx();
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.value = freq;
      gain.gain.value = 0.06;
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      setTimeout(() => {
        osc.stop();
        ctx.close().catch(() => {});
      }, durationMs);
    } catch (_) {
      // Silencio si el navegador bloquea Web Audio
    }
  }

  async function goToStep(step) {
    if ((step === "edit" || step === "export") && !state.sessionId) return;

    if (step !== "capture") {
      setRingLight(false);
      await stopAllCameras();
    }

    state.step = step;
    el.viewCapture.hidden = step !== "capture";
    el.viewEdit.hidden = step !== "edit";
    el.viewExport.hidden = step !== "export";

    el.navCapture.classList.toggle("active", step === "capture");
    el.navEdit.classList.toggle("active", step === "edit");
    el.navExport.classList.toggle("active", step === "export");

    if (step === "capture") {
      startActiveCamera();
    } else if (step === "edit") {
      drawLocalCropCanvas();
      requestBackendPreview(true);
    } else if (step === "export") {
      await loadExportPreviewAndGenerate();
    }
  }

  function enableSessionNav() {
    el.navEdit.disabled = false;
    el.navExport.disabled = false;
  }

  function setRingLight(enabled) {
    state.ringLight = Boolean(enabled);
    document.body.classList.toggle("ringlight-active", state.ringLight);
    el.btnRingLight.setAttribute("aria-pressed", String(state.ringLight));
    el.ringlightBanner.hidden = !state.ringLight;
    if (!state.ringLight && document.fullscreenElement) {
      document.exitFullscreen().catch(() => {});
    }
  }

  function updateShutterLabel() {
    const tLabel = state.timerSec === 0 ? "ahora" : `${state.timerSec} s`;
    el.shutterLabel.textContent = `Tomar foto (${tLabel} · ráfaga 5)`;
  }

  function setCameraPlaceholder(visible, title = "", desc = "") {
    el.cameraPlaceholder.hidden = !visible;
    if (title) el.placeholderTitle.textContent = title;
    if (desc) el.placeholderDesc.textContent = desc;
  }

  function setDarkWarning(isDark, customText = "") {
    el.darkWarning.hidden = !isDark;
    if (customText) el.darkWarningText.textContent = customText;
  }

  async function stopAllCameras() {
    clearInterval(state.darkMonitorTimer);
    state.darkMonitorTimer = null;
    state.cameraReady = false;
    el.btnShutter.disabled = true;
    setDarkWarning(false);

    if (state.mediaStream) {
      state.mediaStream.getTracks().forEach((track) => track.stop());
      state.mediaStream = null;
    }
    el.webcamVideo.srcObject = null;
    el.webcamVideo.hidden = true;

    if (el.dshowStreamImg.src) el.dshowStreamImg.removeAttribute("src");
    el.dshowStreamImg.hidden = true;

    try { await fetch("/api/camera/dshow/stop", { method: "POST" }); } catch (_) {}
  }

  async function startBrowserCamera(opId) {
    setCameraPlaceholder(
      true,
      "Iniciando cámara de tu ASUS Vivobook…",
      "Solicitando 1920 × 1080 con respaldo automático a 1280 × 720."
    );

    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setCameraPlaceholder(true, "El navegador no expone getUserMedia", "Usa DirectShow (OpenCV) o sube una foto local.");
      el.camResBadge.textContent = "Sin getUserMedia";
      return;
    }

    const attempts = [
      { video: { width: { ideal: 1920 }, height: { ideal: 1080 }, facingMode: "user" }, audio: false },
      { video: { width: { ideal: 1280 }, height: { ideal: 720 }, facingMode: "user" }, audio: false },
      { video: true, audio: false },
    ];

    let stream = null;
    let lastError = null;
    for (const constraints of attempts) {
      try {
        stream = await navigator.mediaDevices.getUserMedia(constraints);
        break;
      } catch (err) {
        lastError = err;
      }
    }

    if (!stream) {
      const msg = lastError && lastError.name === "NotAllowedError"
        ? "Permiso denegado. Permite acceso a la cámara o cambia a DirectShow (OpenCV)."
        : "No se pudo abrir la webcam desde el navegador. Prueba DirectShow (OpenCV) o sube una foto local.";
      setCameraPlaceholder(true, "No se pudo abrir la cámara", msg);
      el.camResBadge.textContent = "Cámara no disponible";
      return;
    }

    if (opId !== state.cameraOpId) {
      stream.getTracks().forEach((t) => t.stop());
      return;
    }
    state.mediaStream = stream;
    el.webcamVideo.srcObject = stream;
    el.webcamVideo.hidden = false;
    el.dshowStreamImg.hidden = true;

    await new Promise((resolve) => {
      if (el.webcamVideo.readyState >= 1) resolve();
      else el.webcamVideo.onloadedmetadata = () => resolve();
    });

    try { await el.webcamVideo.play(); } catch (_) {}

    const w = el.webcamVideo.videoWidth || 1280;
    const h = el.webcamVideo.videoHeight || 720;
    el.camResBadge.textContent = `${w} × ${h} · Navegador`;
    setCameraPlaceholder(false);
    state.cameraReady = true;
    el.btnShutter.disabled = false;
    startBrowserDarkMonitor();
  }

  function startBrowserDarkMonitor() {
    clearInterval(state.darkMonitorTimer);
    const probeCanvas = document.createElement("canvas");
    probeCanvas.width = 96;
    probeCanvas.height = 54;
    const pctx = probeCanvas.getContext("2d", { willReadFrequently: true });

    state.darkMonitorTimer = setInterval(() => {
      if (!state.cameraReady || state.engine !== "browser" || state.step !== "capture") return;
      if (el.webcamVideo.readyState < 2 || el.webcamVideo.videoWidth === 0) return;

      pctx.drawImage(el.webcamVideo, 0, 0, probeCanvas.width, probeCanvas.height);
      const data = pctx.getImageData(0, 0, probeCanvas.width, probeCanvas.height).data;
      const n = data.length / 4;
      let sum = 0;
      let sumSq = 0;
      for (let i = 0; i < data.length; i += 4) {
        const y = 0.2126 * data[i] + 0.7152 * data[i + 1] + 0.0722 * data[i + 2];
        sum += y;
        sumSq += y * y;
      }
      const mean = sum / n;
      const std = Math.sqrt(Math.max(0, sumSq / n - mean * mean));
      setDarkWarning(mean < 16 || (mean < 24 && std < 7));
    }, 800);
  }

  async function startDshowCamera(opId) {
    setCameraPlaceholder(
      true,
      "Abriendo cámara vía DirectShow (cv2.CAP_DSHOW)…",
      "Intentando 1920 × 1080 con respaldo automático a 1280 × 720."
    );

    try {
      const resp = await fetch("/api/camera/dshow/start", { method: "POST" });
      const data = await resp.json();
      if (opId !== state.cameraOpId) return;
      if (!resp.ok) throw new Error(data.detail || "No se pudo abrir DirectShow.");

      el.webcamVideo.hidden = true;
      el.dshowStreamImg.hidden = false;
      el.dshowStreamImg.src = `/api/camera/dshow/stream?t=${Date.now()}`;
      el.camResBadge.textContent = `${data.width} × ${data.height} · DirectShow`;
      setCameraPlaceholder(false);
      state.cameraReady = true;
      el.btnShutter.disabled = false;

      if (data.darkness && data.darkness.is_dark) {
        setDarkWarning(true, data.darkness.warning);
      }

      clearInterval(state.darkMonitorTimer);
      state.darkMonitorTimer = setInterval(async () => {
        if (!state.cameraReady || state.engine !== "dshow" || state.step !== "capture") return;
        try {
          const r = await fetch("/api/camera/dshow/status");
          if (!r.ok) return;
          const st = await r.json();
          if (st.darkness) setDarkWarning(Boolean(st.darkness.is_dark), st.darkness.warning || "");
        } catch (_) {}
      }, 1200);
    } catch (err) {
      setCameraPlaceholder(true, "DirectShow no disponible", err.message);
      el.camResBadge.textContent = "Error DirectShow";
    }
  }

  async function startActiveCamera() {
    const opId = ++state.cameraOpId;
    await stopAllCameras();
    if (opId !== state.cameraOpId) return;
    if (state.engine === "dshow") await startDshowCamera(opId);
    else await startBrowserCamera(opId);
  }
  function sleep(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }

  async function runShutterSequence() {
    if (!state.cameraReady || state.capturing) return;
    state.capturing = true;
    el.btnShutter.disabled = true;

    try {
      if (state.timerSec > 0) {
        el.countdownOverlay.hidden = false;
        el.countdownSub.textContent = "Aléjate un poco de la cámara y mira a la lente";
        for (let s = state.timerSec; s >= 1; s--) {
          el.countdownNumber.textContent = String(s);
          playTone(740, 65);
          await sleep(1000);
        }
      }

      el.countdownOverlay.hidden = false;
      el.countdownNumber.textContent = "●";
      el.countdownSub.textContent = "Capturando ráfaga de 5 cuadros… mantente quieto";
      playTone(1120, 90);

      // Si chkSaveUnmirrored está activo (true), guardamos orientación horizontal real (flip=false)
      const flipHorizontal = !el.chkSaveUnmirrored.checked;
      let resultData;

      if (state.engine === "dshow") {
        const resp = await fetch("/api/camera/dshow/burst", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ mode: state.burstMode, flip_horizontal: flipHorizontal }),
        });
        resultData = await resp.json();
        if (!resp.ok) throw new Error(resultData.detail || "Error al capturar ráfaga DirectShow.");
      } else {
        const form = new FormData();
        form.append("mode", state.burstMode);
        form.append("flip_horizontal", String(flipHorizontal));

        const w = el.webcamVideo.videoWidth;
        const h = el.webcamVideo.videoHeight;
        const capCanvas = document.createElement("canvas");
        capCanvas.width = w;
        capCanvas.height = h;
        const cctx = capCanvas.getContext("2d");

        for (let i = 0; i < 5; i++) {
          el.countdownSub.textContent = `Ráfaga ${i + 1}/5…`;
          cctx.drawImage(el.webcamVideo, 0, 0, w, h);
          const blob = await new Promise((resolve) => capCanvas.toBlob(resolve, "image/jpeg", 0.96));
          if (blob) form.append("files", blob, `frame_${i}.jpg`);
          if (i < 4) await sleep(110);
        }

        el.countdownSub.textContent = "Evaluando nitidez (Laplaciano)…";
        const resp = await fetch("/api/capture/burst", { method: "POST", body: form });
        resultData = await resp.json();
        if (!resp.ok) throw new Error(resultData.detail || "Error al procesar la ráfaga.");
      }

      await openSessionInEditor(resultData, "camera");
    } catch (err) {
      showToast(err.message || "Error al capturar foto.");
    } finally {
      el.countdownOverlay.hidden = true;
      state.capturing = false;
      el.btnShutter.disabled = !state.cameraReady;
    }
  }

  async function handleFileUpload(file) {
    if (!file) return;
    showToast("Cargando foto local…", 2000);
    const form = new FormData();
    form.append("file", file);

    try {
      const resp = await fetch("/api/upload", { method: "POST", body: form });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || "No se pudo cargar la foto.");
      await openSessionInEditor(data, "upload");
    } catch (err) {
      showToast(err.message || "Error al subir el archivo.");
    } finally {
      el.fileInput.value = "";
    }
  }

  async function openSessionInEditor(data, origin) {
    state.sessionId = data.session_id;
    state.sourceWidth = data.width;
    state.sourceHeight = data.height;
    state.exportMeta = null;

    state.edit = {
      zoom: 1.0,
      offset_x: 0.0,
      offset_y: 0.0,
      rotate_deg: 0.0,
      flip_horizontal: false,
      temperature: 0.0,
      brightness: 0.0,
      contrast: 0.0,
      sharpness: 15.0,
      white_bg: false,
      edge_softness: 0.5,
    };
    syncSlidersFromState();

    if (origin === "camera" && data.burst) {
      if (data.burst.mode === "denoise" && data.burst.merged_count > 1) {
        el.burstTelemetry.textContent = `Ráfaga ${data.burst.frame_count} cuadros · Fusión anti-ruido (${data.burst.merged_count} alineados · nitidez ${data.burst.best_score})`;
      } else {
        el.burstTelemetry.textContent = `Ráfaga ${data.burst.frame_count} cuadros · Elegido #${data.burst.best_index + 1} (nitidez ${data.burst.best_score})`;
      }
    } else {
      el.burstTelemetry.textContent = `${data.filename || "Foto local"} · ${data.width} × ${data.height} px`;
    }

    const img = new Image();
    await new Promise((resolve, reject) => {
      img.onload = resolve;
      img.onerror = () => reject(new Error("No se pudo mostrar la imagen fuente."));
      img.src = `/api/session/${state.sessionId}/source.jpg?t=${Date.now()}`;
    });
    state.sourceImageEl = img;

    enableSessionNav();
    await goToStep("edit");

    if (data.darkness && data.darkness.is_dark) {
      showToast("Aviso: la foto parece muy oscura. Puedes usar Luz de relleno o subir brillo.", 4800);
    }
  }

  function computeCropBox(w, h, zoom) {
    const baseH = (w / h) >= ASPECT_5_6 ? h : w / ASPECT_5_6;
    const baseW = (w / h) >= ASPECT_5_6 ? h * ASPECT_5_6 : w;
    const z = clamp(zoom, 1.0, 4.0);
    return { cropW: baseW / z, cropH: baseH / z };
  }

  function clampOffsetsToBounds() {
    if (!state.sourceImageEl) return;
    const w = state.sourceImageEl.naturalWidth;
    const h = state.sourceImageEl.naturalHeight;
    const { cropW, cropH } = computeCropBox(w, h, state.edit.zoom);
    const maxOffX = Math.max(0, (w - cropW) / (2 * w));
    const maxOffY = Math.max(0, (h - cropH) / (2 * h));
    state.edit.offset_x = clamp(state.edit.offset_x, -maxOffX, maxOffX);
    state.edit.offset_y = clamp(state.edit.offset_y, -maxOffY, maxOffY);
  }

  function drawLocalCropCanvas() {
    const img = state.sourceImageEl;
    if (!img) return;
    clampOffsetsToBounds();

    const canvas = el.cropCanvas;
    const ctx = canvas.getContext("2d");
    const cw = canvas.width;
    const ch = canvas.height;
    const w = img.naturalWidth;
    const h = img.naturalHeight;
    const { cropW, cropH } = computeCropBox(w, h, state.edit.zoom);

    const cx = clamp(w * (0.5 + state.edit.offset_x), cropW / 2, w - cropW / 2);
    const cy = clamp(h * (0.5 + state.edit.offset_y), cropH / 2, h - cropH / 2);
    const scale = cw / cropW;

    ctx.save();
    ctx.fillStyle = "#101215";
    ctx.fillRect(0, 0, cw, ch);
    ctx.translate(cw / 2, ch / 2);
    ctx.scale(scale, scale);
    ctx.translate(w / 2 - cx, h / 2 - cy);
    ctx.rotate((-state.edit.rotate_deg * Math.PI) / 180);
    if (state.edit.flip_horizontal) ctx.scale(-1, 1);
    ctx.drawImage(img, -w / 2, -h / 2, w, h);
    ctx.restore();
  }

  function syncSlidersFromState() {
    el.sldZoom.value = state.edit.zoom.toFixed(2);
    el.valZoom.textContent = `${state.edit.zoom.toFixed(2)}×`;
    el.sldRotate.value = state.edit.rotate_deg.toFixed(1);
    el.valRotate.textContent = `${state.edit.rotate_deg.toFixed(1)}°`;
    el.sldTemp.value = String(Math.round(state.edit.temperature));
    el.valTemp.textContent = String(Math.round(state.edit.temperature));
    el.sldBrightness.value = String(Math.round(state.edit.brightness));
    el.valBrightness.textContent = String(Math.round(state.edit.brightness));
    el.sldContrast.value = String(Math.round(state.edit.contrast));
    el.valContrast.textContent = String(Math.round(state.edit.contrast));
    el.sldSharpness.value = String(Math.round(state.edit.sharpness));
    el.valSharpness.textContent = String(Math.round(state.edit.sharpness));
    el.chkWhiteBg.checked = state.edit.white_bg;
    el.edgeSoftnessWrap.hidden = !state.edit.white_bg;
    el.sldEdgeSoftness.value = String(Math.round(state.edit.edge_softness * 100));
    el.valEdgeSoftness.textContent = `${Math.round(state.edit.edge_softness * 100)}%`;
  }

  function scheduleBackendPreview(delayMs = 120) {
    clearTimeout(state.previewDebounceId);
    state.previewDebounceId = setTimeout(() => { requestBackendPreview(false); }, delayMs);
  }

  async function requestBackendPreview(immediate = false) {
    if (!state.sessionId) return;
    if (immediate) clearTimeout(state.previewDebounceId);

    if (state.previewAbortCtrl) state.previewAbortCtrl.abort();
    const ctrl = new AbortController();
    state.previewAbortCtrl = ctrl;
    el.processingBadge.hidden = false;

    try {
      const resp = await fetch(`/api/session/${state.sessionId}/preview`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(state.edit),
        signal: ctrl.signal,
      });
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({}));
        throw new Error(err.detail || "No se pudo actualizar la vista previa.");
      }

      const segWarn = resp.headers.get("X-Segmentation-Warning");
      if (segWarn === "no-subject") showToast("No se detectó un rostro claro para remover el fondo; prueba acercar o iluminar mejor.", 4200);
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const oldUrl = state.previewObjectUrl;
      state.previewObjectUrl = url;
      el.processedPreviewImg.src = url;
      if (oldUrl) URL.revokeObjectURL(oldUrl);
    } catch (err) {
      if (err.name !== "AbortError") showToast(err.message || "Error al procesar la foto.");
    } finally {
      if (state.previewAbortCtrl === ctrl) el.processingBadge.hidden = true;
    }
  }

  function initCropInteractions() {
    let dragging = false;
    let startX = 0;
    let startY = 0;
    let startOffX = 0;
    let startOffY = 0;

    el.cropViewport.addEventListener("pointerdown", (e) => {
      if (!state.sourceImageEl || e.button !== 0) return;
      dragging = true;
      startX = e.clientX;
      startY = e.clientY;
      startOffX = state.edit.offset_x;
      startOffY = state.edit.offset_y;
      el.cropViewport.classList.add("dragging");
      el.cropViewport.setPointerCapture(e.pointerId);
      drawLocalCropCanvas();
    });

    el.cropViewport.addEventListener("pointermove", (e) => {
      if (!dragging || !state.sourceImageEl) return;
      const rect = el.cropViewport.getBoundingClientRect();
      const w = state.sourceImageEl.naturalWidth;
      const h = state.sourceImageEl.naturalHeight;
      const { cropW, cropH } = computeCropBox(w, h, state.edit.zoom);

      const dxNorm = ((e.clientX - startX) / rect.width) * (cropW / w);
      const dyNorm = ((e.clientY - startY) / rect.height) * (cropH / h);

      state.edit.offset_x = startOffX - dxNorm;
      state.edit.offset_y = startOffY - dyNorm;
      clampOffsetsToBounds();
      drawLocalCropCanvas();
    });

    function finishDrag(e) {
      if (!dragging) return;
      dragging = false;
      el.cropViewport.classList.remove("dragging");
      try { el.cropViewport.releasePointerCapture(e.pointerId); } catch (_) {}
      requestBackendPreview(true);
    }

    el.cropViewport.addEventListener("pointerup", finishDrag);
    el.cropViewport.addEventListener("pointercancel", finishDrag);

    el.cropViewport.addEventListener("wheel", (e) => {
      if (!state.sourceImageEl) return;
      e.preventDefault();
      const delta = e.deltaY < 0 ? 0.1 : -0.1;
      state.edit.zoom = clamp(Number((state.edit.zoom + delta).toFixed(2)), 1.0, 4.0);
      clampOffsetsToBounds();
      syncSlidersFromState();
      el.cropViewport.classList.add("dragging");
      drawLocalCropCanvas();
      clearTimeout(state.previewDebounceId);
      state.previewDebounceId = setTimeout(async () => {
        await requestBackendPreview(true);
        el.cropViewport.classList.remove("dragging");
      }, 140);
    }, { passive: false });
  }

  async function loadExportPreviewAndGenerate() {
    if (!state.sessionId) return;
    el.exportStatus.hidden = true;
    showToast("Generando planilla 4×6\" a 300 DPI…", 1800);

    try {
      const [previewResp, exportResp] = await Promise.all([
        fetch(`/api/session/${state.sessionId}/sheet-preview`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(state.edit),
        }),
        fetch(`/api/session/${state.sessionId}/export`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(state.edit),
        }),
      ]);

      if (!previewResp.ok || !exportResp.ok) throw new Error("No se pudo generar la planilla a 300 DPI.");

      const previewBlob = await previewResp.blob();
      const url = URL.createObjectURL(previewBlob);
      const oldUrl = state.sheetObjectUrl;
      state.sheetObjectUrl = url;
      el.sheetPreviewImg.src = url;
      if (oldUrl) URL.revokeObjectURL(oldUrl);

      state.exportMeta = await exportResp.json();
      const fSheet = state.exportMeta.files.sheet;
      const fInd = state.exportMeta.files.individual;
      el.exportStatus.textContent =
        `Guardado en exports/ · Planilla: ${(fSheet.bytes / 1024).toFixed(0)} KB · Individual: ${(fInd.bytes / 1024).toFixed(0)} KB`;
      el.exportStatus.hidden = false;
    } catch (err) {
      showToast(err.message || "Error al exportar archivos.");
    }
  }

  function triggerDownload(url, filename) {
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
  }

  function bindEvents() {
    el.navCapture.addEventListener("click", () => goToStep("capture"));
    el.navEdit.addEventListener("click", () => goToStep("edit"));
    el.navExport.addEventListener("click", () => goToStep("export"));

    el.btnRingLight.addEventListener("click", () => setRingLight(!state.ringLight));
    el.btnExitRingLight.addEventListener("click", () => setRingLight(false));
    el.btnFullscreen.addEventListener("click", () => {
      if (!document.fullscreenElement) document.documentElement.requestFullscreen().catch(() => {});
      else document.exitFullscreen().catch(() => {});
    });

    [el.engBrowser, el.engDshow].forEach((btn) => {
      btn.addEventListener("click", () => {
        const next = btn.dataset.engine;
        if (next === state.engine) return;
        state.engine = next;
        el.engBrowser.classList.toggle("active", next === "browser");
        el.engDshow.classList.toggle("active", next === "dshow");
        startActiveCamera();
      });
    });

    el.btnRetryCamera.addEventListener("click", () => startActiveCamera());
    const switchToDshow = () => {
      state.engine = "dshow";
      el.engBrowser.classList.remove("active");
      el.engDshow.classList.add("active");
      startActiveCamera();
    };
    el.btnTryDshow.addEventListener("click", switchToDshow);
    el.btnSwitchToDshowWarn.addEventListener("click", switchToDshow);

    document.querySelectorAll("[data-timer]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.timerSec = Number(btn.dataset.timer);
        document.querySelectorAll("[data-timer]").forEach((b) => b.classList.toggle("active", b === btn));
        updateShutterLabel();
      });
    });

    document.querySelectorAll("[data-burst]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.burstMode = btn.dataset.burst;
        document.querySelectorAll("[data-burst]").forEach((b) => b.classList.toggle("active", b === btn));
      });
    });

    el.chkPreviewMirror.addEventListener("change", () => {
      el.viewfinderStage.classList.toggle("mirrored", el.chkPreviewMirror.checked);
    });
    el.chkShowLiveGuide.addEventListener("change", () => {
      el.liveGuideLayer.hidden = !el.chkShowLiveGuide.checked;
    });

    el.btnShutter.addEventListener("click", runShutterSequence);
    const openPicker = () => el.fileInput.click();
    el.btnUploadQuick.addEventListener("click", openPicker);
    el.btnUploadFromWarn.addEventListener("click", openPicker);
    el.uploadDropzone.addEventListener("click", openPicker);
    el.uploadDropzone.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openPicker(); }
    });
    el.fileInput.addEventListener("change", () => {
      if (el.fileInput.files && el.fileInput.files[0]) handleFileUpload(el.fileInput.files[0]);
    });

    ["dragenter", "dragover"].forEach((ev) => {
      el.uploadDropzone.addEventListener(ev, (e) => { e.preventDefault(); el.uploadDropzone.classList.add("drag-over"); });
    });
    ["dragleave", "drop"].forEach((ev) => {
      el.uploadDropzone.addEventListener(ev, (e) => { e.preventDefault(); el.uploadDropzone.classList.remove("drag-over"); });
    });
    el.uploadDropzone.addEventListener("drop", (e) => {
      const file = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
      if (file) handleFileUpload(file);
    });

    el.chkEditGuide.addEventListener("change", () => { el.editGuideSvg.hidden = !el.chkEditGuide.checked; });

    const startCompare = () => { drawLocalCropCanvas(); el.cropViewport.classList.add("comparing"); };
    const endCompare = () => el.cropViewport.classList.remove("comparing");
    el.btnCompareOriginal.addEventListener("pointerdown", startCompare);
    el.btnCompareOriginal.addEventListener("pointerup", endCompare);
    el.btnCompareOriginal.addEventListener("pointerleave", endCompare);
    el.btnCompareOriginal.addEventListener("pointercancel", endCompare);

    el.sldZoom.addEventListener("input", () => {
      state.edit.zoom = Number(el.sldZoom.value);
      el.valZoom.textContent = `${state.edit.zoom.toFixed(2)}×`;
      clampOffsetsToBounds();
      el.cropViewport.classList.add("dragging");
      drawLocalCropCanvas();
      clearTimeout(state.previewDebounceId);
      state.previewDebounceId = setTimeout(async () => {
        await requestBackendPreview(true);
        el.cropViewport.classList.remove("dragging");
      }, 120);
    });

    el.sldRotate.addEventListener("input", () => {
      state.edit.rotate_deg = Number(el.sldRotate.value);
      el.valRotate.textContent = `${state.edit.rotate_deg.toFixed(1)}°`;
      el.cropViewport.classList.add("dragging");
      drawLocalCropCanvas();
      clearTimeout(state.previewDebounceId);
      state.previewDebounceId = setTimeout(async () => {
        await requestBackendPreview(true);
        el.cropViewport.classList.remove("dragging");
      }, 120);
    });

    el.btnResetCrop.addEventListener("click", () => {
      state.edit.zoom = 1.0;
      state.edit.offset_x = 0.0;
      state.edit.offset_y = 0.0;
      state.edit.rotate_deg = 0.0;
      syncSlidersFromState();
      drawLocalCropCanvas();
      requestBackendPreview(true);
    });

    el.btnFlipEdit.addEventListener("click", () => {
      state.edit.flip_horizontal = !state.edit.flip_horizontal;
      drawLocalCropCanvas();
      requestBackendPreview(true);
    });

    el.btnRetake.addEventListener("click", () => goToStep("capture"));

    el.sldTemp.addEventListener("input", () => {
      state.edit.temperature = Number(el.sldTemp.value);
      el.valTemp.textContent = String(state.edit.temperature);
      scheduleBackendPreview(90);
    });

    el.btnAutoWB.addEventListener("click", async () => {
      if (!state.sessionId) return;
      try {
        const resp = await fetch(`/api/session/${state.sessionId}/auto-wb`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(state.edit),
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || "No se pudo calcular balance automático.");
        state.edit.temperature = Math.round(data.temperature);
        syncSlidersFromState();
        requestBackendPreview(true);
        showToast(`Balance de blancos ajustado a ${state.edit.temperature}`);
      } catch (err) {
        showToast(err.message);
      }
    });

    el.sldBrightness.addEventListener("input", () => {
      state.edit.brightness = Number(el.sldBrightness.value);
      el.valBrightness.textContent = String(state.edit.brightness);
      scheduleBackendPreview(90);
    });

    el.sldContrast.addEventListener("input", () => {
      state.edit.contrast = Number(el.sldContrast.value);
      el.valContrast.textContent = String(state.edit.contrast);
      scheduleBackendPreview(90);
    });

    el.sldSharpness.addEventListener("input", () => {
      state.edit.sharpness = Number(el.sldSharpness.value);
      el.valSharpness.textContent = String(state.edit.sharpness);
      scheduleBackendPreview(90);
    });

    el.chkWhiteBg.addEventListener("change", () => {
      state.edit.white_bg = el.chkWhiteBg.checked;
      el.edgeSoftnessWrap.hidden = !state.edit.white_bg;
      requestBackendPreview(true);
    });

    el.sldEdgeSoftness.addEventListener("input", () => {
      state.edit.edge_softness = Number(el.sldEdgeSoftness.value) / 100;
      el.valEdgeSoftness.textContent = `${Math.round(state.edit.edge_softness * 100)}%`;
      scheduleBackendPreview(140);
    });

    el.btnResetAdjust.addEventListener("click", () => {
      state.edit.temperature = 0;
      state.edit.brightness = 0;
      state.edit.contrast = 0;
      state.edit.sharpness = 15;
      syncSlidersFromState();
      requestBackendPreview(true);
    });

    el.btnGoToExport.addEventListener("click", () => goToStep("export"));
    el.btnBackToEdit.addEventListener("click", () => goToStep("edit"));

    el.btnDownloadSheet.addEventListener("click", async () => {
      if (!state.exportMeta) await loadExportPreviewAndGenerate();
      if (state.exportMeta) {
        triggerDownload(state.exportMeta.files.sheet.download_url, state.exportMeta.files.sheet.filename);
        showToast("Descargando planilla_4x6_farmacias_guadalajara.jpg");
      }
    });

    el.btnDownloadIndividual.addEventListener("click", async () => {
      if (!state.exportMeta) await loadExportPreviewAndGenerate();
      if (state.exportMeta) {
        triggerDownload(state.exportMeta.files.individual.download_url, state.exportMeta.files.individual.filename);
        showToast("Descargando foto_infantil_individual.jpg");
      }
    });

    el.btnOpenExportsDir.addEventListener("click", async () => {
      try { await fetch("/api/exports/open-folder", { method: "POST" }); }
      catch (_) { showToast("No se pudo abrir la carpeta exports/."); }
    });

    document.addEventListener("keydown", (e) => {
      const tag = (e.target && e.target.tagName) || "";
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (e.key === "l" || e.key === "L") {
        setRingLight(!state.ringLight);
      } else if (e.key === "Escape" && state.ringLight) {
        setRingLight(false);
      } else if (e.code === "Space" && state.step === "capture" && state.cameraReady && !state.capturing) {
        e.preventDefault();
        runShutterSequence();
      }
    });

    window.addEventListener("beforeunload", () => {
      if (state.mediaStream) state.mediaStream.getTracks().forEach((t) => t.stop());
      navigator.sendBeacon("/api/camera/dshow/stop");
    });
  }

  updateShutterLabel();
  initCropInteractions();
  bindEvents();
  startActiveCamera();
})();
