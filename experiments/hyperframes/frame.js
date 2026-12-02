/* HyperFrames owns the clock. Nothing here depends on the previous frame. */
(() => {
  const canvas = document.querySelector("canvas");
  const ctx = canvas.getContext("2d", {alpha: false});
  const {scenes, duration} = window.PRODUCTION;
  const draw = window.paintScene;
  if (typeof draw !== "function") throw new Error("window.paintScene must be a function");

  function renderAt(time) {
    const seek = Math.max(0, Math.min(duration - 1 / 60, time));
    const index = scenes.findIndex(scene => seek < scene.end);
    const scene = scenes[index];
    const elapsed = seek - scene.start;
    const progress = elapsed / (scene.end - scene.start);
    ctx.reset();
    ctx.imageSmoothingEnabled = false;
    draw(ctx, scene, elapsed, progress, window.Pixels);
    if (index && elapsed < .24) {
      // A stepping, six-column pixel wipe; the previous shot has its own clock.
      const previous = scenes[index - 1];
      ctx.save();
      ctx.beginPath();
      for (let column = 0; column < 6; column++) {
        const reveal = window.Pixels.clamp(elapsed / .20 - column * .035);
        const height = Math.floor((1 - reveal) * 80) * 4;
        ctx.rect(column * 30, column % 2 ? 320 - height : 0, 30, height);
      }
      ctx.clip();
      draw(ctx, previous, previous.end - previous.start, 1, window.Pixels);
      ctx.restore();
    }
  }

  window.addEventListener("hf-seek", event => renderAt(event.detail.time));
  renderAt(0);
})();
