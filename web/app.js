(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);

  const els = {
    connectionSubtitle: $("connectionSubtitle"),
    sseDot: $("sseDot"),
    deviceNameBtn: $("deviceNameBtn"),
    deviceNameLabel: $("deviceNameLabel"),
    installAppBtn: $("installAppBtn"),
    lockToggleBtn: $("lockToggleBtn"),
    lockToggleLabel: $("lockToggleLabel"),
    offlineBanner: $("offlineBanner"),
    retryConnectBtn: $("retryConnectBtn"),
    changeHostBtn: $("changeHostBtn"),
    pinGate: $("pinGate"),
    pinForm: $("pinForm"),
    pinInput: $("pinInput"),
    pinError: $("pinError"),
    mainContent: $("mainContent"),
    hostBar: $("hostBar"),
    endpointSelect: $("endpointSelect"),
    copyUrlBtn: $("copyUrlBtn"),
    tunnelToggleBtn: $("tunnelToggleBtn"),
    receiveDirText: $("receiveDirText"),
    openFolderBtn: $("openFolderBtn"),
    changeFolderBtn: $("changeFolderBtn"),
    hostPinBadge: $("hostPinBadge"),
    hostPinValue: $("hostPinValue"),
    receiveHeroCard: $("receiveHeroCard"),
    receiveHeroTitle: $("receiveHeroTitle"),
    receiveZipBtn: $("receiveZipBtn"),
    dismissReceiveHeroBtn: $("dismissReceiveHeroBtn"),
    receiveHeroList: $("receiveHeroList"),
    pcQrGrid: $("pcQrGrid"),
    qrModeUploadBtn: $("qrModeUploadBtn"),
    qrModeInstallBtn: $("qrModeInstallBtn"),
    receiveQrHint: $("receiveQrHint"),
    receiveQrImg: $("receiveQrImg"),
    receiveQrUrlText: $("receiveQrUrlText"),
    copyReceiveQrBtn: $("copyReceiveQrBtn"),
    tunnelHelpBar: $("tunnelHelpBar"),
    tunnelHelpText: $("tunnelHelpText"),
    tunnelCardBtn: $("tunnelCardBtn"),
    pcDropZone: $("pcDropZone"),
    pcFileInput: $("pcFileInput"),
    pcFolderInput: $("pcFolderInput"),
    pcPickFilesBtn: $("pcPickFilesBtn"),
    pcPickFolderBtn: $("pcPickFolderBtn"),
    pcSendQrPanel: $("pcSendQrPanel"),
    pcSendQrTitle: $("pcSendQrTitle"),
    pcSendQrSub: $("pcSendQrSub"),
    pcSendQrImg: $("pcSendQrImg"),
    pcSendQrUrlText: $("pcSendQrUrlText"),
    copyPcSendQrBtn: $("copyPcSendQrBtn"),
    pcResetSendQrBtn: $("pcResetSendQrBtn"),
    mobileSendCard: $("mobileSendCard"),
    mobileShareLastQrBtn: $("mobileShareLastQrBtn"),
    mobileTargetPills: $("mobileTargetPills"),
    mobileDropZone: $("mobileDropZone"),
    mobileFileInput: $("mobileFileInput"),
    mobilePickFilesBtn: $("mobilePickFilesBtn"),
    uploadProgressCard: $("uploadProgressCard"),
    uploadSummaryText: $("uploadSummaryText"),
    uploadList: $("uploadList"),
    textShareForm: $("textShareForm"),
    textShareInput: $("textShareInput"),
    textTargetSelect: $("textTargetSelect"),
    devicesCount: $("devicesCount"),
    devicesList: $("devicesList"),
    feedSubtitle: $("feedSubtitle"),
    clearFeedBtn: $("clearFeedBtn"),
    feedEmpty: $("feedEmpty"),
    feedList: $("feedList"),
    qrModal: $("qrModal"),
    qrModalTitle: $("qrModalTitle"),
    qrModalSub: $("qrModalSub"),
    qrModalImg: $("qrModalImg"),
    qrModalUrl: $("qrModalUrl"),
    qrModalCopyBtn: $("qrModalCopyBtn"),
    installModal: $("installModal"),
    installInstructions: $("installInstructions"),
    switchHostModal: $("switchHostModal"),
    switchHostForm: $("switchHostForm"),
    switchHostInput: $("switchHostInput"),
    helpBtn: $("helpBtn"),
    helpModal: $("helpModal"),
    helpTunnelAction: $("helpTunnelAction"),
    helpStartTunnelBtn: $("helpStartTunnelBtn"),
    qrRepoBtn: $("qrRepoBtn"),
    shareRepoBtn: $("shareRepoBtn"),
    toast: $("toast"),
  };

  function detectPlatform() {
    const ua = navigator.userAgent || "";
    if (/iPhone/i.test(ua)) return { kind: "ios", label: "iPhone" };
    if (/iPad/i.test(ua)) return { kind: "ios", label: "iPad" };
    if (/Android/i.test(ua)) return { kind: "android", label: "Android" };
    if (/Macintosh|Mac OS X/i.test(ua)) return { kind: "mac", label: "Mac" };
    if (/Windows/i.test(ua)) return { kind: "windows", label: "Windows PC" };
    if (/Linux/i.test(ua)) return { kind: "linux", label: "Linux PC" };
    return { kind: "web", label: "Device" };
  }

  const platformInfo = detectPlatform();
  const urlParams = new URLSearchParams(window.location.search);
  const initialMode = urlParams.get("mode") || "";
  const initialBatch = urlParams.get("batch") || "";
  const urlToken = urlParams.get("k") || "";

  if (urlToken) {
    localStorage.setItem("qrdrop_token", urlToken);
  }

  function getOrCreateDeviceId() {
    let id = localStorage.getItem("qrdrop_device_id");
    if (!id) {
      id = "dev_" + Math.random().toString(36).slice(2, 10);
      localStorage.setItem("qrdrop_device_id", id);
    }
    return id;
  }

  const state = {
    deviceId: getOrCreateDeviceId(),
    deviceName: localStorage.getItem("qrdrop_device_name") || platformInfo.label,
    deviceKind: platformInfo.kind,
    token: urlToken || localStorage.getItem("qrdrop_token") || "",
    isHost: false,
    hostName: "PC",
    lockEnabled: false,
    accessToken: "",
    pin: "",
    tunnelAvailable: false,
    tunnelStatus: "off",
    tunnelUrl: "",
    tunnelError: "",
    endpoints: [],
    selectedBaseUrl: localStorage.getItem("qrdrop_base_url") || "",
    receiveQrMode: "upload", // "upload" | "install"
    activePcSendBatchId: "",
    activeMobileBatchId: "",
    focusedBatchId: initialBatch,
    heroDismissed: false,
    selectedTarget: "pc",
    devices: [],
    items: [],
    sse: null,
    deferredInstallPrompt: null,
    uploads: new Map(),
  };

  els.deviceNameLabel.textContent = state.deviceName;

  // -------------------------------------------------------------------------
  // Helpers
  // -------------------------------------------------------------------------

  let toastTimer = null;
  function showToast(msg) {
    els.toast.textContent = msg;
    els.toast.classList.remove("hidden");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => els.toast.classList.add("hidden"), 2600);
  }

  async function copyText(text) {
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
        showToast("Copied!");
        return true;
      }
    } catch (_) {}
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.left = "-9999px";
    document.body.appendChild(ta);
    ta.focus();
    ta.select();
    let ok = false;
    try {
      ok = document.execCommand("copy");
    } catch (_) {}
    ta.remove();
    showToast(ok ? "Copied!" : "Copy failed — select manually");
    return ok;
  }

  function authHeaders(extra = {}) {
    const h = { ...extra };
    if (state.token) h["X-Auth-Token"] = state.token;
    return h;
  }

  function withTokenParam(url) {
    const activeToken = state.accessToken || state.token;
    if (!state.lockEnabled || !activeToken) return url;
    const sep = url.includes("?") ? "&" : "?";
    return `${url}${sep}k=${encodeURIComponent(activeToken)}`;
  }

  function qrImgSrc(targetUrl) {
    return `/api/qr.svg?text=${encodeURIComponent(targetUrl)}`;
  }

  function getActiveBaseUrl() {
    if (state.selectedBaseUrl && state.endpoints.some((e) => e.url === state.selectedBaseUrl)) {
      return state.selectedBaseUrl;
    }
    if (state.endpoints.length > 0) {
      return state.endpoints[0].url;
    }
    return window.location.origin;
  }

  function formatSize(bytes) {
    const units = ["B", "KB", "MB", "GB", "TB"];
    let val = bytes;
    let idx = 0;
    while (val >= 1024 && idx < units.length - 1) {
      val /= 1024;
      idx++;
    }
    return idx === 0 ? `${val} B` : `${val.toFixed(1)} ${units[idx]}`;
  }

  function timeAgo(ts) {
    const diff = Math.max(0, Math.floor(Date.now() / 1000 - ts));
    if (diff < 10) return "just now";
    if (diff < 60) return `${diff}s ago`;
    if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
    return new Date(ts * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }

  function isStandalonePwa() {
    return window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true;
  }

  // -------------------------------------------------------------------------
  // Modals & Install App Guide
  // -------------------------------------------------------------------------

  function openQrModal(title, subtitle, url) {
    els.qrModalTitle.textContent = title;
    els.qrModalSub.textContent = subtitle;
    els.qrModalImg.src = qrImgSrc(url);
    els.qrModalUrl.textContent = url;
    els.qrModal.dataset.url = url;
    els.qrModal.classList.remove("hidden");
  }

  function closeModal(id) {
    $(id).classList.add("hidden");
  }

  document.addEventListener("click", (e) => {
    const closeTarget = e.target.closest("[data-close]");
    if (closeTarget) {
      closeModal(closeTarget.dataset.close);
    }
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      document.querySelectorAll(".modal:not(.hidden)").forEach((m) => m.classList.add("hidden"));
    }
  });

  function renderInstallModal() {
    const isIos = /iPhone|iPad|iPod/i.test(navigator.userAgent);
    const isAndroid = /Android/i.test(navigator.userAgent);
    let html = "";
    if (isIos) {
      html = `
        <div class="install-step"><strong>1.</strong> Open this page in <strong>Safari</strong> (if you scanned with another app, tap the Safari compass icon).</div>
        <div class="install-step"><strong>2.</strong> Tap the <strong>Share</strong> button (square with upward arrow) at the bottom/top bar.</div>
        <div class="install-step"><strong>3.</strong> Scroll down and tap <strong>"Add to Home Screen"</strong> &rarr; <strong>Add</strong>.</div>
      `;
    } else if (isAndroid) {
      html = `
        <div class="install-step"><strong>1.</strong> Tap the <strong>Menu (&vellip;)</strong> icon in the top-right of Chrome / Edge / Samsung Internet.</div>
        <div class="install-step"><strong>2.</strong> Tap <strong>"Add to Home screen"</strong> or <strong>"Install app"</strong>.</div>
        <div class="install-step"><strong>3.</strong> Tap <strong>Install / Add</strong> to place Send_file right on your home screen.</div>
      `;
    } else {
      html = `
        <div class="install-step"><strong>On iPhone / iPad:</strong> Open in Safari &rarr; Tap <strong>Share</strong> &rarr; <strong>Add to Home Screen</strong>.</div>
        <div class="install-step"><strong>On Android:</strong> Open in Chrome &rarr; Tap <strong>Menu (&vellip;)</strong> &rarr; <strong>Add to Home screen</strong>.</div>
        <div class="install-step"><strong>On Desktop Chrome / Edge:</strong> Click the install icon in the address bar or menu &rarr; <strong>Install Send_file</strong>.</div>
      `;
    }
    els.installInstructions.innerHTML = html;
    els.installModal.classList.remove("hidden");
  }

  // -------------------------------------------------------------------------
  // Rendering
  // -------------------------------------------------------------------------

  function renderHeader() {
    els.connectionSubtitle.textContent = state.isHost
      ? `${state.hostName} · Host`
      : `Connected`;

    if (!state.isHost && !isStandalonePwa()) {
      els.installAppBtn.classList.remove("hidden");
    } else {
      els.installAppBtn.classList.add("hidden");
    }

    if (state.isHost) {
      els.lockToggleBtn.classList.remove("hidden");
      els.lockToggleLabel.textContent = state.lockEnabled ? "PIN Locked" : "Open Wi-Fi";
      els.lockToggleBtn.classList.toggle("accent", state.lockEnabled);
    } else {
      els.lockToggleBtn.classList.add("hidden");
    }
  }

  function renderHostControls() {
    if (!state.isHost) {
      els.hostBar.classList.add("hidden");
      els.pcQrGrid.classList.add("hidden");
      els.mobileSendCard.classList.remove("hidden");
      return;
    }

    els.hostBar.classList.remove("hidden");
    els.pcQrGrid.classList.remove("hidden");
    els.mobileSendCard.classList.add("hidden");

    const current = getActiveBaseUrl();
    els.endpointSelect.innerHTML = "";
    for (const ep of state.endpoints) {
      const opt = document.createElement("option");
      opt.value = ep.url;
      opt.textContent = ep.label;
      if (ep.url === current) opt.selected = true;
      els.endpointSelect.appendChild(opt);
    }

    if (state.lockEnabled && state.pin) {
      els.hostPinBadge.classList.remove("hidden");
      els.hostPinValue.textContent = state.pin;
    } else {
      els.hostPinBadge.classList.add("hidden");
    }

    renderReceiveQr();
    renderPcSendQr();
    renderTunnelControls();
  }

  function renderTunnelControls() {
    if (els.helpTunnelAction) {
      const canOffer = state.isHost && state.tunnelAvailable && state.tunnelStatus === "off";
      els.helpTunnelAction.classList.toggle("hidden", !canOffer);
    }
    if (!state.isHost || !state.tunnelAvailable) {
      els.tunnelToggleBtn.classList.add("hidden");
      els.tunnelHelpBar.classList.add("hidden");
      return;
    }

    els.tunnelToggleBtn.classList.remove("hidden");
    els.tunnelHelpBar.classList.remove("hidden");

    if (state.tunnelStatus === "starting") {
      els.tunnelToggleBtn.textContent = "Starting...";
      els.tunnelToggleBtn.disabled = true;
      els.tunnelCardBtn.textContent = "Starting...";
      els.tunnelCardBtn.disabled = true;
      els.tunnelHelpText.textContent = "Connecting tunnel...";
    } else if (state.tunnelStatus === "active") {
      els.tunnelToggleBtn.textContent = "Stop Tunnel";
      els.tunnelToggleBtn.disabled = false;
      els.tunnelCardBtn.textContent = "Stop Tunnel";
      els.tunnelCardBtn.disabled = false;
      els.tunnelHelpText.textContent = "HTTPS Tunnel active.";
    } else {
      els.tunnelToggleBtn.textContent = "HTTPS Tunnel";
      els.tunnelToggleBtn.disabled = false;
      els.tunnelCardBtn.textContent = "HTTPS Tunnel";
      els.tunnelCardBtn.disabled = false;
      els.tunnelHelpText.textContent = state.tunnelError
        ? state.tunnelError
        : "Blocked on Wi-Fi?";
    }
  }

  function renderReceiveQr() {
    const base = getActiveBaseUrl();
    const isInstall = state.receiveQrMode === "install";
    els.qrModeUploadBtn.classList.toggle("active", !isInstall);
    els.qrModeInstallBtn.classList.toggle("active", isInstall);

    const targetUrl = isInstall
      ? withTokenParam(`${base}/?source=app`)
      : withTokenParam(`${base}/?mode=send`);

    els.receiveQrHint.textContent = isInstall
      ? "Scan, then Add to Home Screen."
      : "Scan from phone to send.";

    els.receiveQrImg.src = qrImgSrc(targetUrl);
    els.receiveQrUrlText.textContent = targetUrl;
    els.receiveQrUrlText.dataset.url = targetUrl;
  }

  function renderPcSendQr() {
    if (!state.activePcSendBatchId) {
      els.pcSendQrPanel.classList.add("hidden");
      els.pcResetSendQrBtn.classList.add("hidden");
      return;
    }
    const batchItems = state.items.filter((it) => it.batchId === state.activePcSendBatchId && it.kind === "file");
    if (batchItems.length === 0) {
      els.pcSendQrPanel.classList.add("hidden");
      els.pcResetSendQrBtn.classList.add("hidden");
      return;
    }
    const base = getActiveBaseUrl();
    const url = withTokenParam(`${base}/?mode=receive&batch=${encodeURIComponent(state.activePcSendBatchId)}`);
    const totalBytes = batchItems.reduce((acc, it) => acc + (it.size || 0), 0);
    els.pcSendQrTitle.textContent =
      batchItems.length === 1
        ? batchItems[0].name
        : `${batchItems.length} files`;
    els.pcSendQrSub.textContent = formatSize(totalBytes);
    els.pcSendQrImg.src = qrImgSrc(url);
    els.pcSendQrUrlText.textContent = url;
    els.pcSendQrUrlText.dataset.url = url;
    els.pcSendQrPanel.classList.remove("hidden");
    els.pcResetSendQrBtn.classList.remove("hidden");
  }

  function renderTargetsAndDevices() {
    const others = state.devices.filter((d) => d.id !== state.deviceId);
    els.devicesCount.textContent = `${state.devices.length} online`;

    els.devicesList.innerHTML = "";
    for (const dev of state.devices) {
      const chip = document.createElement("div");
      chip.className = "device-chip";
      const you = dev.id === state.deviceId ? " (You)" : "";
      const hostTag = dev.isHost ? " · PC Host" : "";
      chip.innerHTML = `<span class="status-dot online"></span><span></span>`;
      chip.querySelector("span:last-child").textContent = `${dev.name}${you}${hostTag}`;
      els.devicesList.appendChild(chip);
    }

    // Target pills for Mobile Send card
    const targetOptions = [
      { id: "pc", label: `PC (${state.hostName})` },
      { id: "all", label: "All Devices" },
      ...others.filter((d) => !d.isHost).map((d) => ({ id: d.id, label: d.name })),
    ];

    if (!targetOptions.some((t) => t.id === state.selectedTarget)) {
      state.selectedTarget = "pc";
    }

    els.mobileTargetPills.innerHTML = "";
    for (const opt of targetOptions) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "target-pill" + (state.selectedTarget === opt.id ? " active" : "");
      btn.textContent = opt.label;
      btn.addEventListener("click", () => {
        state.selectedTarget = opt.id;
        renderTargetsAndDevices();
      });
      els.mobileTargetPills.appendChild(btn);
    }

    // Text target select
    const prevVal = els.textTargetSelect.value;
    els.textTargetSelect.innerHTML = "";
    for (const opt of targetOptions) {
      const o = document.createElement("option");
      o.value = opt.id;
      o.textContent = `To: ${opt.label}`;
      els.textTargetSelect.appendChild(o);
    }
    if (prevVal && targetOptions.some((t) => t.id === prevVal)) {
      els.textTargetSelect.value = prevVal;
    } else {
      els.textTargetSelect.value = state.isHost ? "all" : "pc";
    }
  }

  function createItemRow(item) {
    const row = document.createElement("div");
    row.className = "file-row";
    if (item.kind === "text") {
      row.classList.add("is-text");
    } else if (item.savedToPc) {
      row.classList.add("from-remote");
    }

    const main = document.createElement("div");
    main.className = "file-main";

    if (item.kind === "file" && item.mime && item.mime.startsWith("image/")) {
      const img = document.createElement("img");
      img.className = "file-thumb";
      img.src = withTokenParam(item.previewUrl);
      img.alt = item.name;
      img.loading = "lazy";
      main.appendChild(img);
    } else {
      const icon = document.createElement("div");
      icon.className = "file-badge-icon";
      if (item.kind === "text") {
        icon.textContent = "TXT";
      } else {
        const ext = (item.name.split(".").pop() || "FILE").slice(0, 4).toUpperCase();
        icon.textContent = ext;
      }
      main.appendChild(icon);
    }

    const info = document.createElement("div");
    info.className = "file-info";

    const title = document.createElement("div");
    title.className = "file-name";
    title.textContent = item.name;
    info.appendChild(title);

    const meta = document.createElement("div");
    meta.className = "file-meta";
    const originText = item.senderName ? `From ${item.senderName}` : "";
    const statusText = item.savedToPc ? "Saved on PC" : item.target === "mobile" ? "Ready for Mobile" : "Shared";
    meta.textContent = [item.sizeLabel, originText, statusText, timeAgo(item.createdAt)].filter(Boolean).join(" · ");
    info.appendChild(meta);

    if (item.kind === "text" && item.text) {
      const pre = document.createElement("div");
      pre.className = "text-preview";
      pre.textContent = item.text;
      info.appendChild(pre);
    }

    main.appendChild(info);
    row.appendChild(main);

    const actions = document.createElement("div");
    actions.className = "file-actions";

    if (item.kind === "file") {
      const dl = document.createElement("a");
      dl.className = "btn small primary";
      dl.href = withTokenParam(item.downloadUrl);
      dl.download = item.name;
      dl.textContent = "Download";
      actions.appendChild(dl);

      const qrBtn = document.createElement("button");
      qrBtn.type = "button";
      qrBtn.className = "btn small";
      qrBtn.textContent = "Show QR";
      qrBtn.addEventListener("click", () => {
        const base = getActiveBaseUrl();
        const url = withTokenParam(`${base}/?mode=receive&batch=${encodeURIComponent(item.batchId)}`);
        openQrModal(`QR for "${item.name}"`, `${item.sizeLabel} · Scan on any phone or PC to download`, url);
      });
      actions.appendChild(qrBtn);
    } else if (item.kind === "text" && item.text) {
      const copyBtn = document.createElement("button");
      copyBtn.type = "button";
      copyBtn.className = "btn small primary";
      copyBtn.textContent = "Copy";
      copyBtn.addEventListener("click", () => copyText(item.text));
      actions.appendChild(copyBtn);

      if (/^https?:\/\//i.test(item.text.trim())) {
        const openA = document.createElement("a");
        openA.className = "btn small";
        openA.href = item.text.trim();
        openA.target = "_blank";
        openA.rel = "noopener noreferrer";
        openA.textContent = "Open";
        actions.appendChild(openA);
      }
    }

    const delBtn = document.createElement("button");
    delBtn.type = "button";
    delBtn.className = "btn small ghost";
    delBtn.textContent = "Remove";
    delBtn.addEventListener("click", async () => {
      await fetch(`/api/items/${encodeURIComponent(item.id)}`, {
        method: "DELETE",
        headers: authHeaders(),
      });
    });
    actions.appendChild(delBtn);

    row.appendChild(actions);
    return row;
  }

  function renderReceiveHero() {
    if (state.isHost || state.heroDismissed || !state.focusedBatchId) {
      els.receiveHeroCard.classList.add("hidden");
      return;
    }
    const batchFiles = state.items.filter(
      (it) => it.batchId === state.focusedBatchId && it.kind === "file"
    );
    if (batchFiles.length === 0) {
      els.receiveHeroCard.classList.add("hidden");
      return;
    }
    els.receiveHeroTitle.textContent =
      batchFiles.length === 1
        ? `1 File Ready (${batchFiles[0].sizeLabel})`
        : `${batchFiles.length} Files Ready`;

    if (batchFiles.length > 1) {
      els.receiveZipBtn.href = withTokenParam(`/api/batch/${encodeURIComponent(state.focusedBatchId)}/zip`);
      els.receiveZipBtn.classList.remove("hidden");
    } else {
      els.receiveZipBtn.classList.add("hidden");
    }

    els.receiveHeroList.innerHTML = "";
    for (const item of batchFiles) {
      els.receiveHeroList.appendChild(createItemRow(item));
    }
    els.receiveHeroCard.classList.remove("hidden");
  }

  function renderFeed() {
    // Filter items: on specific remote devices, hide items targeted exclusively at another remote device unless sender/PC/all
    const visible = state.items.filter((it) => {
      if (state.isHost) return true;
      if (it.target === "all" || it.target === "mobile" || it.target === "pc") return true;
      return it.target === state.deviceId || it.senderId === state.deviceId;
    });

    els.feedEmpty.classList.toggle("hidden", visible.length > 0);
    els.feedList.innerHTML = "";
    for (const item of visible) {
      els.feedList.appendChild(createItemRow(item));
    }

    renderReceiveHero();
    renderPcSendQr();
  }

  function renderUploads() {
    const entries = Array.from(state.uploads.values());
    els.uploadProgressCard.classList.toggle("hidden", entries.length === 0);
    if (entries.length === 0) return;

    const doneCount = entries.filter((u) => u.done).length;
    els.uploadSummaryText.textContent = `${doneCount}/${entries.length} finished`;
    els.uploadList.innerHTML = "";

    for (const u of entries) {
      const div = document.createElement("div");
      div.className = "progress-item";
      const pct = Math.min(100, Math.round(u.pct));
      div.innerHTML = `
        <div class="progress-head">
          <span></span>
          <span>${u.error ? "Failed" : u.done ? "Done" : `${pct}% · ${u.speedText}`}</span>
        </div>
        <div class="progress-track"><div class="progress-fill" style="width:${pct}%"></div></div>
      `;
      div.querySelector(".progress-head span:first-child").textContent = `${u.name} (${formatSize(u.size)})`;
      els.uploadList.appendChild(div);
    }
  }

  // -------------------------------------------------------------------------
  // Streaming + Chunked Upload Engine (Bypasses 100 MB Proxy/Tunnel Limits)
  // -------------------------------------------------------------------------

  const UPLOAD_CHUNK_SIZE = 20 * 1024 * 1024; // 20 MB per chunk (<100 MB Cloudflare cap)

  function xhrPostBlob(url, blob, headers, onProgress) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", url, true);
      for (const [k, v] of Object.entries(headers || {})) {
        xhr.setRequestHeader(k, v);
      }
      if (onProgress) {
        xhr.upload.onprogress = onProgress;
      }
      xhr.onload = () => {
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(xhr.responseText);
        } else {
          reject(new Error(`HTTP ${xhr.status}`));
        }
      };
      xhr.onerror = () => reject(new Error("Network error"));
      xhr.onabort = () => reject(new Error("Aborted"));
      xhr.send(blob);
    });
  }

  async function uploadSingleFile(file, batchId, target, saveToPc, entry) {
    const startTime = performance.now();
    const updateProgress = (loadedBytes) => {
      const elapsedSec = Math.max(0.05, (performance.now() - startTime) / 1000);
      const mbps = (loadedBytes / (1024 * 1024)) / elapsedSec;
      entry.pct = file.size > 0 ? Math.min(100, (loadedBytes / file.size) * 100) : 100;
      entry.speedText = `${mbps.toFixed(1)} MB/s`;
      renderUploads();
    };

    if (file.size <= UPLOAD_CHUNK_SIZE) {
      await xhrPostBlob(
        "/api/upload",
        file,
        authHeaders({
          "Content-Type": "application/octet-stream",
          "X-File-Name": encodeURIComponent(file.name),
          "X-Batch-Id": batchId,
          "X-Target": target,
          "X-Sender-Id": state.deviceId,
          "X-Sender-Name": encodeURIComponent(state.deviceName),
          "X-Save-To-PC": saveToPc ? "true" : "false",
        }),
        (ev) => {
          if (ev.lengthComputable) updateProgress(ev.loaded);
        }
      );
      return;
    }

    // Large file: automatic 20 MB chunked upload with per-chunk retries
    const totalChunks = Math.ceil(file.size / UPLOAD_CHUNK_SIZE);
    const initRes = await fetch("/api/upload/init", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({
        fileName: file.name,
        fileSize: file.size,
        chunkSize: UPLOAD_CHUNK_SIZE,
        totalChunks,
        batchId,
        target,
        senderId: state.deviceId,
        senderName: state.deviceName,
        saveToPc,
      }),
    });
    if (!initRes.ok) {
      throw new Error(`Init failed (${initRes.status})`);
    }
    const initData = await initRes.json();
    const uploadId = initData.uploadId;

    try {
      for (let idx = 0; idx < totalChunks; idx++) {
        const start = idx * UPLOAD_CHUNK_SIZE;
        const end = Math.min(file.size, start + UPLOAD_CHUNK_SIZE);
        const slice = file.slice(start, end);

        let sent = false;
        let lastErr = null;
        for (let attempt = 1; attempt <= 3 && !sent; attempt++) {
          try {
            await xhrPostBlob(
              `/api/upload/chunk?uploadId=${encodeURIComponent(uploadId)}&index=${idx}`,
              slice,
              authHeaders({
                "Content-Type": "application/octet-stream",
                "X-Upload-Id": uploadId,
                "X-Chunk-Index": String(idx),
              }),
              (ev) => {
                if (ev.lengthComputable) updateProgress(start + ev.loaded);
              }
            );
            sent = true;
          } catch (err) {
            lastErr = err;
            if (attempt < 3) {
              await new Promise((r) => setTimeout(r, attempt * 1000));
            }
          }
        }
        if (!sent) throw lastErr || new Error(`Chunk ${idx} failed`);
        updateProgress(end);
      }

      const compRes = await fetch("/api/upload/complete", {
        method: "POST",
        headers: authHeaders({ "Content-Type": "application/json" }),
        body: JSON.stringify({ uploadId }),
      });
      if (!compRes.ok) {
        throw new Error(`Finalize failed (${compRes.status})`);
      }
    } catch (err) {
      fetch("/api/upload/abort", {
        method: "POST",
        headers: authHeaders({ "Content-Type": "application/json" }),
        body: JSON.stringify({ uploadId }),
      }).catch(() => {});
      throw err;
    }
  }

  function uploadFileList(fileList, target, saveToPc) {
    const files = Array.from(fileList || []).filter((f) => f && f.size >= 0);
    if (files.length === 0) return;

    const batchId = "b_" + Math.random().toString(36).slice(2, 10);
    if (state.isHost) {
      state.activePcSendBatchId = batchId;
    } else {
      state.activeMobileBatchId = batchId;
      els.mobileShareLastQrBtn.classList.remove("hidden");
    }

    let okCount = 0;
    const batchUids = [];

    (async () => {
      for (const file of files) {
        const uid = "u_" + Math.random().toString(36).slice(2, 10);
        batchUids.push(uid);
        const entry = {
          id: uid,
          name: file.name,
          size: file.size,
          pct: 0,
          speedText: "0 MB/s",
          done: false,
          error: false,
        };
        state.uploads.set(uid, entry);
        renderUploads();

        try {
          await uploadSingleFile(file, batchId, target, saveToPc, entry);
          entry.pct = 100;
          entry.done = true;
          okCount++;
        } catch (_) {
          entry.error = true;
          showToast(`Upload failed for ${file.name}`);
        }
        renderUploads();
      }

      setTimeout(() => {
        for (const uid of batchUids) {
          const v = state.uploads.get(uid);
          if (v && v.done) state.uploads.delete(uid);
        }
        renderUploads();
      }, 1600);
      if (okCount > 0) {
        showToast(
          state.isHost
            ? `QR ready for ${okCount} file(s)!`
            : `Sent ${okCount} file(s)!`
        );
      }
    })();
  }

  // -------------------------------------------------------------------------
  // Connection & SSE Live Sync
  // -------------------------------------------------------------------------

  function applyServerState(data) {
    state.isHost = Boolean(data.isHost);
    document.body.classList.toggle("is-remote", !state.isHost);
    state.hostName = data.hostName || "PC";
    state.lockEnabled = Boolean(data.lockEnabled);
    state.tunnelAvailable = Boolean(data.tunnelAvailable);
    state.tunnelStatus = data.tunnelStatus || "off";
    state.tunnelUrl = data.tunnelUrl || "";
    state.tunnelError = data.tunnelError || "";
    if (data.accessToken) state.accessToken = data.accessToken;
    if (data.pin) state.pin = data.pin;
    if (Array.isArray(data.endpoints)) state.endpoints = data.endpoints;
    if (data.receiveDir) els.receiveDirText.textContent = data.receiveDir;
    if (Array.isArray(data.devices)) state.devices = data.devices;
    if (Array.isArray(data.items)) state.items = data.items;

    if (state.isHost && !state.activePcSendBatchId) {
      const cliItem = state.items.find((it) => it.senderId === "pc_cli" && it.kind === "file");
      if (cliItem) state.activePcSendBatchId = cliItem.batchId;
    }

    renderHeader();
    renderHostControls();
    renderTargetsAndDevices();
    renderFeed();
  }

  function connectSSE() {
    if (state.sse) {
      state.sse.close();
      state.sse = null;
    }
    const qs = new URLSearchParams({
      deviceId: state.deviceId,
      name: state.deviceName,
      kind: state.deviceKind,
    });
    if (state.token) qs.set("k", state.token);

    const es = new EventSource(`/api/events?${qs.toString()}`);
    state.sse = es;

    es.onopen = () => {
      els.sseDot.classList.add("online");
      els.offlineBanner.classList.add("hidden");
    };

    es.onerror = () => {
      els.sseDot.classList.remove("online");
    };

    es.addEventListener("init", (e) => {
      applyServerState(JSON.parse(e.data));
    });

    es.addEventListener("devices", (e) => {
      const payload = JSON.parse(e.data);
      state.devices = payload.devices || [];
      renderTargetsAndDevices();
    });

    es.addEventListener("item_added", (e) => {
      const payload = JSON.parse(e.data);
      const item = payload.item;
      if (!item) return;
      state.items = [item, ...state.items.filter((x) => x.id !== item.id)];
      // Auto-surface incoming PC-to-Mobile files on mobile if sender isn't self
      if (!state.isHost && item.senderId !== state.deviceId && item.kind === "file" && (item.target === "mobile" || item.target === "all" || item.target === state.deviceId)) {
        state.focusedBatchId = item.batchId;
        state.heroDismissed = false;
      }
      renderFeed();
    });

    es.addEventListener("item_removed", (e) => {
      const payload = JSON.parse(e.data);
      state.items = state.items.filter((x) => x.id !== payload.id);
      renderFeed();
    });

    es.addEventListener("cleared", () => {
      state.items = [];
      state.activePcSendBatchId = "";
      renderFeed();
    });

    es.addEventListener("settings_updated", (e) => {
      const payload = JSON.parse(e.data);
      if (payload.receiveDir) els.receiveDirText.textContent = payload.receiveDir;
      if (typeof payload.lockEnabled === "boolean") {
        state.lockEnabled = payload.lockEnabled;
        refreshInfo();
      }
    });

    es.addEventListener("tunnel_updated", (e) => {
      const payload = JSON.parse(e.data);
      state.tunnelStatus = payload.tunnelStatus || "off";
      state.tunnelUrl = payload.tunnelUrl || "";
      state.tunnelError = payload.tunnelError || "";
      if (typeof payload.lockEnabled === "boolean") state.lockEnabled = payload.lockEnabled;
      if (Array.isArray(payload.endpoints)) state.endpoints = payload.endpoints;
      if (state.tunnelStatus === "active" && state.tunnelUrl) {
        state.selectedBaseUrl = state.tunnelUrl;
        showToast("HTTPS Tunnel ready! Scan the updated QR code.");
      } else if (state.tunnelStatus === "off" && state.endpoints.length > 0) {
        state.selectedBaseUrl = state.endpoints[0].url;
      }
      renderHeader();
      renderHostControls();
    });
  }

  async function refreshInfo() {
    try {
      const res = await fetch("/api/info", { headers: authHeaders() });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      els.offlineBanner.classList.add("hidden");

      if (data.locked) {
        els.pinGate.classList.remove("hidden");
        els.mainContent.classList.add("hidden");
        state.hostName = data.hostName || "PC";
        renderHeader();
        return;
      }

      els.pinGate.classList.add("hidden");
      els.mainContent.classList.remove("hidden");
      applyServerState(data);
      connectSSE();
    } catch (_) {
      els.sseDot.classList.remove("online");
      els.offlineBanner.classList.remove("hidden");
    }
  }

  // -------------------------------------------------------------------------
  // Event Bindings
  // -------------------------------------------------------------------------

  // PIN unlock
  els.pinForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    els.pinError.classList.add("hidden");
    const res = await fetch("/api/auth", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pin: els.pinInput.value.trim() }),
    });
    const data = await res.json();
    if (res.ok && data.ok) {
      state.token = data.token;
      localStorage.setItem("qrdrop_token", data.token);
      els.pinInput.value = "";
      await refreshInfo();
    } else {
      els.pinError.textContent = data.error || "Wrong PIN";
      els.pinError.classList.remove("hidden");
    }
  });

  // Device rename
  els.deviceNameBtn.addEventListener("click", async () => {
    const next = prompt("Name this device (visible to your other devices):", state.deviceName);
    if (!next || !next.trim()) return;
    state.deviceName = next.trim().slice(0, 48);
    localStorage.setItem("qrdrop_device_name", state.deviceName);
    els.deviceNameLabel.textContent = state.deviceName;
    await fetch("/api/device/rename", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ deviceId: state.deviceId, name: state.deviceName }),
    });
  });

  // Install Mobile App button
  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    state.deferredInstallPrompt = e;
  });

  els.installAppBtn.addEventListener("click", async () => {
    if (state.deferredInstallPrompt) {
      state.deferredInstallPrompt.prompt();
      await state.deferredInstallPrompt.userChoice;
      state.deferredInstallPrompt = null;
      return;
    }
    renderInstallModal();
  });

  // Host Controls
  els.endpointSelect.addEventListener("change", () => {
    state.selectedBaseUrl = els.endpointSelect.value;
    localStorage.setItem("qrdrop_base_url", state.selectedBaseUrl);
    renderReceiveQr();
    renderPcSendQr();
  });

  els.copyUrlBtn.addEventListener("click", () => copyText(withTokenParam(getActiveBaseUrl())));

  async function toggleTunnel() {
    if (state.tunnelStatus === "starting") return;
    const isStop = state.tunnelStatus === "active";
    const endpoint = isStop ? "/api/tunnel/stop" : "/api/tunnel/start";
    const res = await fetch(endpoint, { method: "POST", headers: authHeaders() });
    const data = await res.json();
    if (res.ok && data.ok) {
      if (!isStop) {
        state.tunnelStatus = data.tunnelStatus || "starting";
        state.lockEnabled = Boolean(data.lockEnabled);
        if (data.accessToken) state.accessToken = data.accessToken;
        if (data.pin) state.pin = data.pin;
        renderHeader();
        renderHostControls();
      }
    } else {
      showToast(data.error || "Could not update tunnel");
    }
  }

  els.tunnelToggleBtn.addEventListener("click", toggleTunnel);
  els.tunnelCardBtn.addEventListener("click", toggleTunnel);
  els.copyReceiveQrBtn.addEventListener("click", () => copyText(els.receiveQrUrlText.dataset.url || ""));
  els.copyPcSendQrBtn.addEventListener("click", () => copyText(els.pcSendQrUrlText.dataset.url || ""));
  els.qrModalCopyBtn.addEventListener("click", () => copyText(els.qrModal.dataset.url || ""));

  els.qrModeUploadBtn.addEventListener("click", () => {
    state.receiveQrMode = "upload";
    renderReceiveQr();
  });

  els.qrModeInstallBtn.addEventListener("click", () => {
    state.receiveQrMode = "install";
    renderReceiveQr();
  });

  els.openFolderBtn.addEventListener("click", async () => {
    await fetch("/api/open-folder", { method: "POST", headers: authHeaders() });
  });

  els.changeFolderBtn.addEventListener("click", async () => {
    const current = els.receiveDirText.textContent;
    const next = prompt("Enter folder path on this PC where mobile uploads should save:", current);
    if (!next || !next.trim() || next.trim() === current) return;
    const res = await fetch("/api/settings", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ receiveDir: next.trim() }),
    });
    const data = await res.json();
    if (!res.ok) {
      showToast(data.error || "Could not update folder");
    } else {
      els.receiveDirText.textContent = data.receiveDir;
      showToast("Save folder updated");
    }
  });

  els.lockToggleBtn.addEventListener("click", async () => {
    const res = await fetch("/api/settings", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ lockEnabled: !state.lockEnabled }),
    });
    const data = await res.json();
    if (res.ok) {
      state.lockEnabled = Boolean(data.lockEnabled);
      state.accessToken = data.accessToken || "";
      state.pin = data.pin || "";
      renderHeader();
      renderHostControls();
      showToast(state.lockEnabled ? `PIN Lock enabled (${state.pin})` : "Open Wi-Fi mode enabled");
    }
  });

  // PC Drop Zone & Pickers
  function bindDropZone(zone, onDropFiles) {
    zone.addEventListener("dragover", (e) => {
      e.preventDefault();
      zone.classList.add("dragover");
    });
    zone.addEventListener("dragleave", () => zone.classList.remove("dragover"));
    zone.addEventListener("drop", (e) => {
      e.preventDefault();
      zone.classList.remove("dragover");
      if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length) {
        onDropFiles(e.dataTransfer.files);
      }
    });
  }

  bindDropZone(els.pcDropZone, (files) => uploadFileList(files, "mobile", false));
  bindDropZone(els.mobileDropZone, (files) => {
    const saveToPc = state.selectedTarget === "pc" || state.selectedTarget === "all";
    uploadFileList(files, state.selectedTarget, saveToPc);
  });

  els.pcPickFilesBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    els.pcFileInput.click();
  });
  els.pcPickFolderBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    els.pcFolderInput.click();
  });
  els.pcDropZone.addEventListener("click", () => els.pcFileInput.click());

  els.pcFileInput.addEventListener("change", () => {
    uploadFileList(els.pcFileInput.files, "mobile", false);
    els.pcFileInput.value = "";
  });
  els.pcFolderInput.addEventListener("change", () => {
    uploadFileList(els.pcFolderInput.files, "mobile", false);
    els.pcFolderInput.value = "";
  });

  els.pcResetSendQrBtn.addEventListener("click", () => {
    state.activePcSendBatchId = "";
    renderPcSendQr();
  });

  // Mobile Pickers & Show QR
  els.mobilePickFilesBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    els.mobileFileInput.click();
  });
  els.mobileDropZone.addEventListener("click", () => els.mobileFileInput.click());
  els.mobileFileInput.addEventListener("change", () => {
    const saveToPc = state.selectedTarget === "pc" || state.selectedTarget === "all";
    uploadFileList(els.mobileFileInput.files, state.selectedTarget, saveToPc);
    els.mobileFileInput.value = "";
  });

  els.mobileShareLastQrBtn.addEventListener("click", () => {
    if (!state.activeMobileBatchId) return;
    const base = getActiveBaseUrl();
    const url = withTokenParam(`${base}/?mode=receive&batch=${encodeURIComponent(state.activeMobileBatchId)}`);
    openQrModal("Share to Nearby Device", "Have another phone or PC scan this QR code to download", url);
  });

  els.dismissReceiveHeroBtn.addEventListener("click", () => {
    state.heroDismissed = true;
    renderReceiveHero();
  });

  // Text / Link Send
  els.textShareForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const text = els.textShareInput.value.trim();
    if (!text) return;
    const res = await fetch("/api/text", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({
        text,
        senderId: state.deviceId,
        senderName: state.deviceName,
        target: els.textTargetSelect.value || "all",
      }),
    });
    if (res.ok) {
      els.textShareInput.value = "";
      showToast("Text sent!");
    }
  });

  els.clearFeedBtn.addEventListener("click", async () => {
    await fetch("/api/clear", { method: "POST", headers: authHeaders() });
    showToast("Transfer list cleared");
  });

  // Offline / Switch Host Recovery
  els.retryConnectBtn.addEventListener("click", () => refreshInfo());
  els.changeHostBtn.addEventListener("click", () => {
    els.switchHostInput.value = window.location.origin;
    els.switchHostModal.classList.remove("hidden");
  });
  els.switchHostForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const dest = els.switchHostInput.value.trim();
    if (dest) window.location.href = dest;
  });

  if (els.helpBtn) {
    els.helpBtn.addEventListener("click", () => {
      renderTunnelControls();
      els.helpModal.classList.remove("hidden");
    });
  }

  if (els.helpStartTunnelBtn) {
    els.helpStartTunnelBtn.addEventListener("click", async () => {
      closeModal("helpModal");
      await toggleTunnel();
    });
  }

  const REPO_URL = "https://github.com/buildmyceo/Send_fiel";

  if (els.qrRepoBtn) {
    els.qrRepoBtn.addEventListener("click", () => {
      openQrModal("Send_file on GitHub", "Scan to view or install Send_file", REPO_URL);
    });
  }

  if (els.shareRepoBtn) {
    els.shareRepoBtn.addEventListener("click", async () => {
      if (navigator.share) {
        try {
          await navigator.share({
            title: "Send_file — QR & Wi-Fi File Share",
            text: "Free, zero-setup QR & Wi-Fi file sharing across Mac, PC, iOS & Android.",
            url: REPO_URL,
          });
          return;
        } catch (_) {}
      }
      await copyText(REPO_URL);
    });
  }

  // Register Service Worker for PWA
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }

  // Auto-open install instructions if user specifically scanned App QR (?source=app)
  if (urlParams.get("source") === "app" && !isStandalonePwa()) {
    setTimeout(() => renderInstallModal(), 500);
  }

  // Welcome Splash auto-dismiss (every page open shows warm Send_file welcome)
  const welcomeSplash = $("welcomeSplash");
  if (welcomeSplash) {
    const dismissSplash = () => {
      welcomeSplash.classList.add("fade-out");
      setTimeout(() => welcomeSplash.classList.add("hidden"), 480);
    };
    welcomeSplash.addEventListener("click", dismissSplash);
    setTimeout(dismissSplash, 1050);
  }

  // Single-Clock Quiet Motion Engine (Entrance, Green Halo Pulse, How It Works Steps)
  function initMotionClock() {
    const reducedMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const blocks = Array.from(document.querySelectorAll(".rise-block"));

    const HOW_STEPS = [
      {
        title: "01 Scan",
        body: "Scan Receive QR on your phone.",
      },
      {
        title: "02 Send",
        body: "Drop files to create a Download QR.",
      },
      {
        title: "03 App",
        body: "Add to Home Screen on iOS or Android.",
      },
      {
        title: "04 Tunnel",
        body: "Switch to HTTPS Tunnel behind VPNs.",
      },
    ];

    const howSlide = $("howSlide");
    const howTitle = $("howTitle");
    const howBody = $("howBody");
    const howPill = $("howPill");
    const howTabs = Array.from(document.querySelectorAll(".how-tab"));
    const pulseHalo = $("pulseHalo");

    let activeStep = 0;
    let holdUntilMs = 0;
    let lastAutoBucket = 0;

    function setHowStep(idx, animateText) {
      if (idx === activeStep && animateText) return;
      activeStep = idx;
      if (howPill) {
        howPill.style.transform = `translateX(${idx * 100}%)`;
      }
      howTabs.forEach((btn, i) => {
        const active = i === idx;
        btn.classList.toggle("active", active);
        btn.setAttribute("aria-selected", active ? "true" : "false");
      });
      const step = HOW_STEPS[idx];
      if (!howSlide || !howTitle || !howBody || !animateText || reducedMotion) {
        if (howTitle) howTitle.textContent = step.title;
        if (howBody) howBody.textContent = step.body;
        return;
      }
      howSlide.classList.add("leaving");
      setTimeout(() => {
        howTitle.textContent = step.title;
        howBody.textContent = step.body;
        howSlide.classList.remove("leaving");
        howSlide.classList.add("entering");
        requestAnimationFrame(() => {
          requestAnimationFrame(() => howSlide.classList.remove("entering"));
        });
      }, 170);
    }

    howTabs.forEach((btn, i) => {
      btn.addEventListener("click", () => {
        const now = clockAnim ? Number(clockAnim.currentTime || 0) : performance.now();
        holdUntilMs = now + 6500;
        setHowStep(i, true);
      });
    });

    if (reducedMotion) {
      blocks.forEach((b) => b.classList.add("settled"));
      setHowStep(0, false);
      return;
    }

    // One hidden Web Animation acts as the shared clock for all quiet motion
    const clockEl = document.createElement("span");
    clockEl.style.display = "none";
    document.body.appendChild(clockEl);
    const clockAnim = typeof clockEl.animate === "function"
      ? clockEl.animate([{ opacity: 1 }, { opacity: 1 }], { duration: 10000000, iterations: 1 })
      : null;

    function tick() {
      const t = clockAnim ? Number(clockAnim.currentTime || 0) : performance.now();

      // Staggered rise entrance (80ms step per block)
      for (let i = 0; i < blocks.length; i++) {
        if (t >= i * 80 && !blocks[i].classList.contains("settled")) {
          blocks[i].classList.add("settled");
        }
      }

      // Green live halo pulse every 1800ms (scale 1 -> 2.4, fade out)
      if (pulseHalo) {
        const p = (t % 1800) / 1800;
        if (els.sseDot && els.sseDot.classList.contains("online")) {
          const scale = 1 + p * 1.4;
          const op = Math.max(0, 0.55 * (1 - p));
          pulseHalo.style.transform = `scale(${scale.toFixed(3)})`;
          pulseHalo.style.opacity = op.toFixed(3);
        } else {
          pulseHalo.style.opacity = "0";
        }
      }

      // How It Works auto-advance every 2400ms unless user clicked & held
      const bucket = Math.floor(t / 2400);
      if (t >= holdUntilMs && bucket !== lastAutoBucket) {
        lastAutoBucket = bucket;
        setHowStep((activeStep + 1) % HOW_STEPS.length, true);
      }

      requestAnimationFrame(tick);
    }

    requestAnimationFrame(tick);
  }

  initMotionClock();

  // Initial boot
  refreshInfo();
})();
