const sheetSlots = new Set(['combobox-content', 'menu-content', 'select-content', 'popover-content', 'dialog-content', 'drawer-content']);
const spatialKeyframeProperties = new Set(['translate', 'transform', 'scale', 'rotate', 'x', 'y']);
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

function nonspatialSheetKeyframes(keyframes: Keyframe[] | PropertyIndexedKeyframes | null) {
  if (!keyframes) return keyframes;
  if (Array.isArray(keyframes)) {
    const finalSpatialValues = new Map<string, unknown>();
    spatialKeyframeProperties.forEach(property => {
      for (let index = keyframes.length - 1; index >= 0; index -= 1) {
        const value = (keyframes[index] as Record<string, unknown>)[property];
        if (value !== undefined) {
          finalSpatialValues.set(property, value);
          break;
        }
      }
    });
    return keyframes.map(frame => {
      const copy = {...frame} as Record<string, unknown>;
      finalSpatialValues.forEach((value, property) => {
        copy[property] = value;
      });
      return copy as Keyframe;
    });
  }
  const copy = {...keyframes} as Record<string, unknown>;
  spatialKeyframeProperties.forEach(property => {
    const value = copy[property];
    if (Array.isArray(value) && value.length) {
      copy[property] = value.map(() => value.at(-1));
    }
  });
  return copy as PropertyIndexedKeyframes;
}

function dampenOpenSheetAnimations() {
  document.querySelectorAll('[data-presentation="sheet"]').forEach(element => {
    element.getAnimations().forEach(animation => {
      const effect = animation.effect;
      if (animation.playState === 'running' && effect instanceof KeyframeEffect) {
        effect.setKeyframes(nonspatialSheetKeyframes(effect.getKeyframes() as Keyframe[]));
        effect.updateTiming({delay: 0, duration: reducedSheetDurationMs, endDelay: 0});
      }
    });
  });
}

export function installReducedMotionWorkaround() {
  if (installed || typeof window === 'undefined' || typeof Element.prototype.animate !== 'function') return;
  installed = true;

  // ui-sdk drives sheet movement with WAAPI, which prefers-reduced-motion CSS cannot reach.
  // This intentionally narrow workaround touches only sheet-presented popups. It removes spatial
  // keyframes under reduced motion while retaining opacity/custom-property feedback and finish events.
  const originalAnimate = Element.prototype.animate;
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');

  Element.prototype.animate = function animate(
    this: Element,
    keyframes: Keyframe[] | PropertyIndexedKeyframes | null,
    options?: number | KeyframeAnimationOptions,
  ) {
    const sheetReducedMotion = reducedMotion.matches && isSheetMotionTarget(this);
    return originalAnimate.call(
      this,
      sheetReducedMotion ? nonspatialSheetKeyframes(keyframes) : keyframes,
      sheetReducedMotion ? dampenedOptions(options) : options,
    );
  };

  reducedMotion.addEventListener('change', () => {
    if (reducedMotion.matches) dampenOpenSheetAnimations();
  });
}
