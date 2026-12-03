import {afterEach, describe, expect, test, vi} from 'vitest';
import {installReducedMotionWorkaround} from '../reduced-motion';

describe('installReducedMotionWorkaround', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    document.body.innerHTML = '';
  });

  test('clamps only ui-sdk sheet-presented popup animations', () => {
    const sheet = document.createElement('div');
    sheet.setAttribute('data-slot', 'combobox-content');
    sheet.setAttribute('data-presentation', 'sheet');
    const desktopPopup = document.createElement('div');
    desktopPopup.setAttribute('data-slot', 'combobox-content');
    const ordinary = document.createElement('div');
    document.body.append(sheet, desktopPopup, ordinary);

    const original = vi.fn(function animate(this: Element, _keyframes: Keyframe[] | PropertyIndexedKeyframes | null, _options?: number | KeyframeAnimationOptions) {
      return {target: this} as unknown as Animation;
    });
    Object.defineProperty(Element.prototype, 'animate', {configurable: true, writable: true, value: original});
    vi.stubGlobal('matchMedia', vi.fn(() => ({
      matches: true,
      media: '(prefers-reduced-motion: reduce)',
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    })) as unknown as typeof matchMedia);

    installReducedMotionWorkaround();

    sheet.animate([], {duration: 500, delay: 30, endDelay: 20});
    desktopPopup.animate([], {duration: 500});
    ordinary.animate([], {duration: 500});

    expect(original.mock.calls[0][1]).toMatchObject({duration: 120, delay: 0, endDelay: 0});
    expect(original.mock.calls[1][1]).toMatchObject({duration: 500});
    expect(original.mock.calls[2][1]).toMatchObject({duration: 500});
  });
});
