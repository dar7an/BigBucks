const sheetSlots = new Set(['combobox-content', 'menu-content', 'select-content', 'popover-content', 'dialog-content', 'drawer-content']);
const reducedSheetDurationMs = 120;
let installed = false;

function isSheetMotionTarget(element: Element) {
  const slot = element.getAttribute('data-slot');
  if (!slot || !sheetSlots.has(slot)) return false;
  return element.getAttribute('data-presentation') === 'sheet' || Boolean(element.closest('[data-presentation="sheet"]'));
}

function dampenedOptions(options: number | KeyframeAnimationOptions | undefined) {
  if (typeof options === 'number') return Math.min(options, reducedSheetDurationMs);
  return {
    ...options,
    delay: 0,
    duration: reducedSheetDurationMs,
    endDelay: 0,
  };
}

function dampenOpenSheetAnimations() {
  document.querySelectorAll('[data-presentation="sheet"]').forEach(element => {
    element.getAnimations().forEach(animation => {
      const effect = animation.effect;
      if (animation.playState === 'running' && effect instanceof KeyframeEffect) {
        effect.updateTiming({delay: 0, duration: reducedSheetDurationMs, endDelay: 0});
      }
    });
  });
}

export function installReducedMotionWorkaround() {
  if (installed || typeof window === 'undefined' || typeof Element.prototype.animate !== 'function') return;
  installed = true;

  // ui-sdk drives sheet movement with WAAPI, which prefers-reduced-motion CSS cannot reach.
  // This intentionally narrow workaround touches only sheet-presented popups and clamps their
  // existing spatial motion to a short, comprehensible duration while preserving finish events.
  const originalAnimate = Element.prototype.animate;
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');

  Element.prototype.animate = function animate(
    this: Element,
    keyframes: Keyframe[] | PropertyIndexedKeyframes | null,
    options?: number | KeyframeAnimationOptions,
  ) {
    const nextOptions = reducedMotion.matches && isSheetMotionTarget(this) ? dampenedOptions(options) : options;
    return originalAnimate.call(this, keyframes, nextOptions);
  };

  reducedMotion.addEventListener('change', () => {
    if (reducedMotion.matches) dampenOpenSheetAnimations();
  });
}
