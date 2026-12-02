const selectAll = document.querySelector("[data-select-all]");
if (selectAll) {
  selectAll.addEventListener("change", () => {
    document.querySelectorAll('input[name="selected"]:not(:disabled)').forEach((item) => {
      item.checked = selectAll.checked;
    });
  });
}
const narrator = document.querySelector("[data-narrator]");
const renderer = document.querySelector("[data-renderer]");
if (renderer) {
  renderer.addEventListener("change", () => {
    document.querySelector("[data-animation-options]").hidden = renderer.value !== "hyperframes";
  });
}
if (narrator) {
  const list = document.querySelector("#voices");
  const voices = JSON.parse(list.dataset.voices);
  narrator.addEventListener("change", () => {
    const voice = narrator.form.elements.voice;
    voice.value = narrator.selectedOptions[0].dataset.voice;
    list.replaceChildren(...(voices[narrator.value] || []).map((name) => {
      const choice = document.createElement("option");
      choice.value = name;
      return choice;
    }));
  });
}
const preview = document.querySelector("[data-voice-preview]");
if (preview) {
  const status = document.querySelector("[data-preview-status]");
  const player = document.querySelector("[data-preview-player]");
  let clip;
  preview.addEventListener("click", async (event) => {
    event.preventDefault();
    preview.disabled = true;
    status.hidden = false;
    status.textContent = "Ses hazırlanıyor…";
    try {
      const response = await fetch(preview.formAction, {method: "POST", body: new FormData(preview.form)});
      if (!response.ok) throw new Error(response.status === 422 ? await response.text() : "Ses alınamadı.");
      if (clip) URL.revokeObjectURL(clip);
      clip = URL.createObjectURL(await response.blob());
      player.src = clip;
      player.hidden = false;
      status.hidden = true;
    } catch (error) {
      status.textContent = error.message;
    } finally {
      preview.disabled = false;
    }
  });
}
for (const media of document.querySelectorAll("video")) {
  media.addEventListener("play", () => {
    for (const other of document.querySelectorAll("video")) {
      if (other !== media) other.pause();
    }
  });
}
if (document.querySelector("[data-refresh]")) {
  setInterval(() => {
    if (!Array.from(document.querySelectorAll("video")).some((video) => !video.paused)) {
      window.location.reload();
    }
  }, 6500);
}
