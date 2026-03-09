const state = {
  config: null,
  packs: [],
  clips: [],
  filteredClips: [],
  selectedIndex: -1,
  selectedPack: "",
  reviewStore: {},
  audioBust: {},
};

const elements = {
  workspacePath: document.querySelector("#workspacePath"),
  generatePackBtn: document.querySelector("#generatePackBtn"),
  generatePackHint: document.querySelector("#generatePackHint"),
  packSelect: document.querySelector("#packSelect"),
  sourcePackSelect: document.querySelector("#sourcePackSelect"),
  newPackInput: document.querySelector("#newPackInput"),
  newNameInput: document.querySelector("#newNameInput"),
  newCsvInput: document.querySelector("#newCsvInput"),
  newVoiceInput: document.querySelector("#newVoiceInput"),
  createPackBtn: document.querySelector("#createPackBtn"),
  createPackStatus: document.querySelector("#createPackStatus"),
  searchInput: document.querySelector("#searchInput"),
  pathFilter: document.querySelector("#pathFilter"),
  statusFilter: document.querySelector("#statusFilter"),
  stats: document.querySelector("#stats"),
  clipMeta: document.querySelector("#clipMeta"),
  clipTitle: document.querySelector("#clipTitle"),
  translationInput: document.querySelector("#translationInput"),
  translationHint: document.querySelector("#translationHint"),
  sourceText: document.querySelector("#sourceText"),
  audioPlayer: document.querySelector("#audioPlayer"),
  synthRow: document.querySelector("#synthRow"),
  saveTextBtn: document.querySelector("#saveTextBtn"),
  synthesizeBtn: document.querySelector("#synthesizeBtn"),
  reloadClipBtn: document.querySelector("#reloadClipBtn"),
  synthStatus: document.querySelector("#synthStatus"),
  prevBtn: document.querySelector("#prevBtn"),
  playBtn: document.querySelector("#playBtn"),
  nextBtn: document.querySelector("#nextBtn"),
  noteInput: document.querySelector("#noteInput"),
  clipList: document.querySelector("#clipList"),
  listSummary: document.querySelector("#listSummary"),
  rowTemplate: document.querySelector("#clipRowTemplate"),
  statusButtons: [...document.querySelectorAll("[data-status]")],
};

function reviewKey(packId) {
  return `voice-review:${packId}`;
}

function getClipReview(clip) {
  return state.reviewStore[clip.id] || { status: "pending", note: "" };
}

function saveReviewStore() {
  if (!state.selectedPack) return;
  localStorage.setItem(
    reviewKey(state.selectedPack),
    JSON.stringify(state.reviewStore),
  );
}

function loadReviewStore(packId) {
  try {
    state.reviewStore = JSON.parse(
      localStorage.getItem(reviewKey(packId)) || "{}",
    );
  } catch {
    state.reviewStore = {};
  }
}

async function fetchJson(url, options = {}) {
  const response = await fetch(url, options);
  if (!response.ok) {
    let details = `Request failed: ${response.status}`;
    try {
      const payload = await response.json();
      if (payload.error) details = payload.error;
    } catch {
      // ignore non-json errors
    }
    throw new Error(details);
  }
  return response.json();
}

function currentClip() {
  if (
    state.selectedIndex < 0 ||
    state.selectedIndex >= state.filteredClips.length
  )
    return null;
  return state.filteredClips[state.selectedIndex];
}

function clipAudioUrl(clip) {
  const bust = state.audioBust[clip.id] || 0;
  return `${clip.url}?v=${bust}`;
}

function setSynthControlsEnabled(enabled) {
  elements.translationInput.readOnly = !enabled;
  elements.saveTextBtn.disabled = !enabled;
  elements.synthesizeBtn.disabled = !enabled;
}

function setSynthesisVisibility(visible) {
  elements.synthRow.classList.toggle("hidden", !visible);
}

function setSaveVisibility(visible) {
  elements.saveTextBtn.classList.toggle("hidden", !visible);
}

function setGeneratePackEnabled(enabled) {
  elements.generatePackBtn.disabled = !enabled;
}

function setStatus(status) {
  const clip = currentClip();
  if (!clip) return;
  state.reviewStore[clip.id] = {
    ...getClipReview(clip),
    status,
    note: elements.noteInput.value,
  };
  updateStatusButtons(status);
  saveReviewStore();
  applyFilters();
  if (status === "approved" && state.filteredClips.length) moveSelection(1);
}

function populatePackOptions() {
  const options = state.packs
    .map(
      (pack) =>
        `<option value="${pack.id}">${pack.name} (${pack.wavCount})</option>`,
    )
    .join("");
  elements.packSelect.innerHTML = options;
  elements.sourcePackSelect.innerHTML = options;
}

function suggestPackFields() {
  const sourcePack = elements.sourcePackSelect.value;
  if (!sourcePack) return;
  if (!elements.newPackInput.value.trim()) {
    elements.newPackInput.value = `${sourcePack}-copy`;
  }
  if (!elements.newNameInput.value.trim()) {
    const source = state.packs.find((pack) => pack.id === sourcePack);
    elements.newNameInput.value = source
      ? `${source.name} Copy`
      : `${sourcePack} Copy`;
  }
  if (!elements.newCsvInput.value.trim()) {
    elements.newCsvInput.value = `voices/${elements.newPackInput.value.trim()}.csv`;
  }
}

function populatePathOptions() {
  const paths = [
    ...new Set(state.clips.map((clip) => clip.path || "ROOT")),
  ].sort();
  elements.pathFilter.innerHTML = [`<option value="">All paths</option>`]
    .concat(paths.map((path) => `<option value="${path}">${path}</option>`))
    .join("");
}

function applyFilters() {
  const query = elements.searchInput.value.trim().toLowerCase();
  const pathFilter = elements.pathFilter.value;
  const statusFilter = elements.statusFilter.value;

  state.filteredClips = state.clips.filter((clip) => {
    const review = getClipReview(clip);
    const haystack = [
      clip.filename,
      clip.translation,
      clip.source,
      clip.context,
      clip.path,
    ]
      .join(" ")
      .toLowerCase();
    const matchesQuery = !query || haystack.includes(query);
    const clipPath = clip.path || "ROOT";
    const matchesPath = !pathFilter || clipPath === pathFilter;
    const matchesStatus = !statusFilter || review.status === statusFilter;
    return matchesQuery && matchesPath && matchesStatus;
  });

  if (!state.filteredClips.length) {
    state.selectedIndex = -1;
  } else if (
    state.selectedIndex < 0 ||
    state.selectedIndex >= state.filteredClips.length
  ) {
    state.selectedIndex = 0;
  }

  renderStats();
  renderList();
  renderCurrentClip();
}

function renderStats() {
  const counts = { pending: 0, approved: 0, "needs-work": 0 };
  state.clips.forEach((clip) => {
    counts[getClipReview(clip).status] += 1;
  });
  elements.stats.innerHTML = [
    `<strong>${state.clips.length}</strong> clips total`,
    `<strong>${counts.pending}</strong> pending`,
    `<strong>${counts.approved}</strong> approved`,
    `<strong>${counts["needs-work"]}</strong> needs work`,
  ].join("<br>");
  elements.listSummary.textContent = `${state.filteredClips.length} visible / ${state.clips.length} total`;
}

function renderList() {
  elements.clipList.innerHTML = "";
  state.filteredClips.forEach((clip, index) => {
    const review = getClipReview(clip);
    const node = elements.rowTemplate.content.firstElementChild.cloneNode(true);
    node.classList.add(`is-${review.status}`);
    if (index === state.selectedIndex) node.classList.add("active");
    node.querySelector(".state-dot").classList.add(review.status);
    node.querySelector(".clip-name").textContent =
      clip.translation || clip.filename;
    node.querySelector(".clip-sub").textContent = [
      clip.filename,
      clip.path || "ROOT",
      clip.source,
    ]
      .filter(Boolean)
      .join(" | ");
    node.querySelector(".clip-state").textContent = review.status;
    node.addEventListener("click", () => {
      state.selectedIndex = index;
      renderList();
      renderCurrentClip();
    });
    elements.clipList.appendChild(node);
  });

  const activeRow = elements.clipList.querySelector(".clip-row.active");
  if (activeRow) activeRow.scrollIntoView({ block: "nearest" });
}

function updateStatusButtons(status) {
  elements.statusButtons.forEach((btn) => {
    btn.classList.toggle("active-status", btn.dataset.status === status);
  });
}

function renderCurrentClip() {
  const currentPack = state.packs.find(
    (pack) => pack.id === state.selectedPack,
  );
  const canGeneratePack = Boolean(currentPack?.canSynthesize);
  setGeneratePackEnabled(canGeneratePack);
  if (canGeneratePack) {
    elements.generatePackHint.textContent =
      "Generate or refresh all missing clips for this pack.";
  } else if (currentPack?.missingEnv?.length) {
    elements.generatePackHint.textContent = `Pack generation hidden until these env vars are set: ${currentPack.missingEnv.join(", ")}.`;
  } else {
    elements.generatePackHint.textContent =
      "Audio Synthesis not configured. Please refer to the README.";
  }

  const clip = currentClip();
  if (!clip) {
    elements.clipMeta.textContent = "No matching clip";
    elements.clipTitle.textContent = "Adjust filters or choose another pack";
    elements.translationInput.value = "";
    elements.sourceText.textContent = "-";
    elements.audioPlayer.removeAttribute("src");
    elements.noteInput.value = "";
    elements.synthStatus.textContent = "Ready";
    elements.translationHint.textContent =
      "Select a clip to review its CSV text.";
    updateStatusButtons("");
    setSynthControlsEnabled(false);
    setSynthesisVisibility(false);
    setSaveVisibility(false);
    return;
  }

  const review = getClipReview(clip);
  elements.clipMeta.textContent = `${clip.filename} | ${clip.path || "ROOT"} | ${review.status}`;
  elements.clipTitle.textContent = clip.translation || clip.filename;
  elements.translationInput.value = clip.translation || "";
  elements.sourceText.textContent = clip.source || "-";
  if (clip.exists) {
    elements.audioPlayer.src = clipAudioUrl(clip);
  } else {
    elements.audioPlayer.removeAttribute("src");
  }
  elements.noteInput.value = review.note || "";
  updateStatusButtons(review.status);
  elements.synthStatus.textContent = clip.canSynthesize
    ? "Ready"
    : clip.canEdit
      ? "Editable"
      : "Read-only";
  if (clip.canSynthesize) {
    elements.translationHint.textContent =
      "Edit the CSV translation and resynthesize this clip.";
  } else if (clip.missingEnv?.length) {
    elements.translationHint.textContent = `Synthesis hidden until these env vars are set: ${clip.missingEnv.join(", ")}.`;
  } else if (clip.canEdit) {
    elements.translationHint.textContent =
      "Edit and save the CSV text for this clip.";
  } else {
    elements.translationHint.textContent =
      "This clip is view-only in the current workspace.";
  }
  setSynthControlsEnabled(Boolean(clip.canEdit));
  setSynthesisVisibility(Boolean(clip.canSynthesize));
  setSaveVisibility(Boolean(clip.canEdit));
  elements.audioPlayer.classList.toggle("hidden", !clip.exists);
}

async function saveCurrentClip() {
  const clip = currentClip();
  if (!clip || !clip.canEdit) return;

  elements.synthStatus.textContent = "Saving...";
  elements.saveTextBtn.disabled = true;

  try {
    const payload = await fetchJson("/api/save-clip", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        pack: state.selectedPack,
        clipId: clip.id,
        translation: elements.translationInput.value.trim(),
      }),
    });

    if (payload.clip) {
      const clipIndex = state.clips.findIndex((entry) => entry.id === clip.id);
      if (clipIndex >= 0) state.clips[clipIndex] = payload.clip;
      const filteredIndex = state.filteredClips.findIndex(
        (entry) => entry.id === clip.id,
      );
      if (filteredIndex >= 0) {
        state.filteredClips[filteredIndex] = payload.clip;
        state.selectedIndex = filteredIndex;
      }
      renderList();
      renderCurrentClip();
    }

    elements.synthStatus.textContent = "Saved";
  } catch (error) {
    elements.synthStatus.textContent = `Error: ${error.message}`;
  } finally {
    elements.saveTextBtn.disabled = false;
  }
}

async function resynthesizeCurrentClip() {
  const clip = currentClip();
  if (!clip || !clip.canSynthesize) return;

  elements.synthStatus.textContent = "Synthesizing...";
  elements.synthesizeBtn.disabled = true;
  elements.saveTextBtn.disabled = true;

  try {
    const payload = await fetchJson("/api/synthesize-clip", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        pack: state.selectedPack,
        clipId: clip.id,
        translation: elements.translationInput.value.trim(),
      }),
    });

    if (payload.clip) {
      const clipIndex = state.clips.findIndex((entry) => entry.id === clip.id);
      if (clipIndex >= 0) state.clips[clipIndex] = payload.clip;
      const filteredIndex = state.filteredClips.findIndex(
        (entry) => entry.id === clip.id,
      );
      if (filteredIndex >= 0) {
        state.filteredClips[filteredIndex] = payload.clip;
        state.selectedIndex = filteredIndex;
      }
      state.audioBust[clip.id] = Date.now();
      renderList();
      renderCurrentClip();
      elements.audioPlayer.load();
    }

    elements.synthStatus.textContent = "Done";
    setSynthControlsEnabled(true);
  } catch (error) {
    elements.synthStatus.textContent = `Error: ${error.message}`;
    setSynthControlsEnabled(true);
  }
}

async function createPack() {
  const sourcePack = elements.sourcePackSelect.value;
  const newPack = elements.newPackInput.value.trim();
  const newName = elements.newNameInput.value.trim();
  const newCsv = elements.newCsvInput.value.trim();
  const newVoice = elements.newVoiceInput.value.trim();

  elements.createPackStatus.textContent = "Creating...";
  elements.createPackBtn.disabled = true;

  try {
    const payload = await fetchJson("/api/create-pack", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sourcePack, newPack, newName, newCsv, newVoice }),
    });

    const packsPayload = await fetchJson("/api/packs");
    state.packs = packsPayload.packs;
    populatePackOptions();
    elements.packSelect.value = payload.pack;
    elements.sourcePackSelect.value = sourcePack;
    await loadPack(payload.pack);
    elements.createPackStatus.textContent = `Created ${payload.pack}`;
  } catch (error) {
    elements.createPackStatus.textContent = `Error: ${error.message}`;
  } finally {
    elements.createPackBtn.disabled = false;
  }
}

async function generateEntirePack() {
  if (!state.selectedPack) return;

  elements.generatePackHint.textContent = "Generating pack...";
  elements.generatePackBtn.disabled = true;

  try {
    await fetchJson("/api/synthesize-pack", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pack: state.selectedPack }),
    });

    const packsPayload = await fetchJson("/api/packs");
    state.packs = packsPayload.packs;
    populatePackOptions();
    elements.packSelect.value = state.selectedPack;
    if (
      [...elements.sourcePackSelect.options].some(
        (option) => option.value === state.selectedPack,
      )
    ) {
      elements.sourcePackSelect.value = state.selectedPack;
    }
    await loadPack(state.selectedPack);
    elements.generatePackHint.textContent = "Pack generation finished.";
  } catch (error) {
    elements.generatePackHint.textContent = `Error: ${error.message}`;
  } finally {
    const currentPack = state.packs.find(
      (pack) => pack.id === state.selectedPack,
    );
    setGeneratePackEnabled(Boolean(currentPack?.canSynthesize));
  }
}

async function loadPack(packId) {
  state.selectedPack = packId;
  loadReviewStore(packId);
  const payload = await fetchJson(
    `/api/clips?pack=${encodeURIComponent(packId)}`,
  );
  state.clips = payload.clips;
  state.selectedIndex = state.clips.length ? 0 : -1;
  populatePathOptions();
  applyFilters();
}

function moveSelection(delta) {
  if (!state.filteredClips.length) return;
  state.selectedIndex =
    (state.selectedIndex + delta + state.filteredClips.length) %
    state.filteredClips.length;
  renderList();
  renderCurrentClip();
}

function togglePlayback() {
  if (!elements.audioPlayer.src) return;
  if (elements.audioPlayer.paused) elements.audioPlayer.play();
  else elements.audioPlayer.pause();
}

function bindEvents() {
  elements.packSelect.addEventListener("change", () =>
    loadPack(elements.packSelect.value),
  );
  elements.generatePackBtn.addEventListener("click", generateEntirePack);
  elements.sourcePackSelect.addEventListener("change", suggestPackFields);
  elements.newPackInput.addEventListener("input", () => {
    if (!elements.newCsvInput.dataset.touched) {
      elements.newCsvInput.value = `voices/${elements.newPackInput.value.trim() || "new-pack"}.csv`;
    }
  });
  elements.newCsvInput.addEventListener("input", () => {
    elements.newCsvInput.dataset.touched = "true";
  });
  elements.searchInput.addEventListener("input", applyFilters);
  elements.pathFilter.addEventListener("change", applyFilters);
  elements.statusFilter.addEventListener("change", applyFilters);
  elements.prevBtn.addEventListener("click", () => moveSelection(-1));
  elements.nextBtn.addEventListener("click", () => moveSelection(1));
  elements.playBtn.addEventListener("click", togglePlayback);
  elements.saveTextBtn.addEventListener("click", saveCurrentClip);
  elements.synthesizeBtn.addEventListener("click", resynthesizeCurrentClip);
  elements.createPackBtn.addEventListener("click", createPack);
  elements.reloadClipBtn.addEventListener("click", () => {
    const clip = currentClip();
    if (!clip || !clip.exists) return;
    state.audioBust[clip.id] = Date.now();
    renderCurrentClip();
    elements.audioPlayer.load();
  });

  elements.noteInput.addEventListener("input", () => {
    const clip = currentClip();
    if (!clip) return;
    state.reviewStore[clip.id] = {
      ...getClipReview(clip),
      note: elements.noteInput.value,
    };
    saveReviewStore();
  });

  elements.statusButtons.forEach((button) => {
    button.addEventListener("click", () => setStatus(button.dataset.status));
  });

  document.addEventListener("keydown", (event) => {
    const activeTag = document.activeElement?.tagName;
    if (["INPUT", "TEXTAREA", "SELECT"].includes(activeTag)) return;
    if (event.code === "Space") {
      event.preventDefault();
      togglePlayback();
    } else if (event.key.toLowerCase() === "j") {
      moveSelection(1);
    } else if (event.key.toLowerCase() === "k") {
      moveSelection(-1);
    } else if (event.key === "1") {
      setStatus("pending");
    } else if (event.key === "2") {
      setStatus("approved");
    } else if (event.key === "3") {
      setStatus("needs-work");
    }
  });
}

async function init() {
  bindEvents();
  state.config = await fetchJson("/api/config");
  elements.workspacePath.textContent = state.config.workspace;
  const payload = await fetchJson("/api/packs");
  state.packs = payload.packs;
  populatePackOptions();
  const defaultPack = state.packs[0];
  if (defaultPack) {
    elements.packSelect.value = defaultPack.id;
    elements.sourcePackSelect.value = defaultPack.id;
    suggestPackFields();
    await loadPack(defaultPack.id);
  } else {
    elements.clipTitle.textContent = "No packs found";
    elements.translationInput.value =
      "Point the server at a workspace with SOUNDS/.";
    elements.translationHint.textContent = "No reviewable clips were found.";
    setSynthControlsEnabled(false);
    setSynthesisVisibility(false);
    setGeneratePackEnabled(false);
  }
}

init().catch((error) => {
  elements.clipTitle.textContent = "Failed to load review app";
  elements.translationInput.value = error.message;
  elements.translationHint.textContent = "The app could not finish loading.";
  setSynthControlsEnabled(false);
  setSynthesisVisibility(false);
  setGeneratePackEnabled(false);
});
