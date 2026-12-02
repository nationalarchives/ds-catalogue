//
// Progressive enhancement: accessible image page → Universal Viewer
// ------------------------------------------------------------------
// Finds [data-uv-enhance], loads Universal Viewer from the universalviewer package,
// checks the IIIF manifest is reachable (prefetched before UV loads), then mounts UV.
// Without JS (or if UV / the manifest can't be loaded), the static fallback stays put
// — UV's hardcoded alert("Unable to load manifest") is avoided by never calling UV.init on a failing URL.
//
// URL model (UV's IIIFURLAdapter):
//   path  — no-JS truth (which static image page this is)
//   hash  — enhanced viewer state (#?cv=…)
//

/**
 * DOM and data attributes for a page that can be upgraded to Universal Viewer.
 *
 * @typedef {object} UvEnhanceElements
 * @property {Element} root - Root `[data-uv-enhance]` element.
 * @property {HTMLElement} mount - UV mount (`#uv-enhanced`).
 * @property {Element|null} fallback - No-JS fallback (`[data-uv-fallback]`), if present.
 * @property {string} manifestUrl - IIIF manifest URL from `data-iiif-manifest`.
 * @property {string|null} stylesheetUrl - Universal Viewer stylesheet from `data-uv-stylesheet`.
 */

/**
 * Result of preflighting the IIIF manifest before calling `UV.init`.
 *
 * @typedef {object} ManifestFetchResult
 * @property {boolean} ok - Whether the manifest is usable by UV.
 * @property {number} [status] - HTTP status, or `0` on network failure.
 * @property {'network'|'status'|'parse'|'empty'} [reason] - Why it is unusable.
 */

/**
 * Collects the enhance root, UV mount, fallback, and related data attributes.
 *
 * @returns {UvEnhanceElements|null} Page context, or `null` if required markup is missing.
 */
function getElements() {
  const root = document.querySelector('[data-uv-enhance]');
  const mount = document.getElementById('uv-enhanced');
  const fallback = root && root.querySelector('[data-uv-fallback]');

  if (!root || !mount) {
    return null;
  }

  const manifestUrl = root.getAttribute('data-iiif-manifest');
  if (!manifestUrl) {
    return null;
  }

  return {
    root,
    mount,
    fallback,
    manifestUrl,
    stylesheetUrl: root.getAttribute('data-uv-stylesheet')
  };
}

/**
 * Universal Viewer exports used to mount the IIIF viewer.
 *
 * @typedef {object} UniversalViewerModule
 * @property {new () => { get: Function, getInitialData: Function, bindTo: Function }} IIIFURLAdapter
 * @property {Function} init
 */

/**
 * Hides the no-JS fallback and shows the UV mount (avoids a flash during prefetch).
 *
 * @param {UvEnhanceElements} elements
 * @returns {void}
 */
function beginEnhancement(elements) {
  if (elements.fallback) {
    elements.fallback.hidden = true;
  }

  elements.mount.hidden = false;
  elements.root.classList.add('tna-image-viewer-enhanced--active');
}

/**
 * Restores the no-JS fallback after a failed enhance attempt.
 *
 * @param {UvEnhanceElements} elements
 * @returns {void}
 */
function restoreFallback(elements) {
  elements.mount.hidden = true;
  elements.root.classList.remove('tna-image-viewer-enhanced--active');

  if (elements.fallback) {
    elements.fallback.hidden = false;
  }
}

/**
 * Restores the fallback and reports why the manifest could not be used.
 * Does not call `UV.init` — that would trigger UV's `alert("Unable to load manifest")`.
 *
 * @param {UvEnhanceElements} elements
 * @param {ManifestFetchResult} result - Outcome of the preflight.
 * @returns {void}
 */
function handleManifestFailure(elements, result) {
  restoreFallback(elements);

  // An empty manifest answers fine, so report it as such rather than as a
  // transport problem: the static fallback is the whole of this record.
  if (result.reason === 'empty') {
    console.warn('IIIF manifest has no canvases to display');
    return;
  }

  console.warn('IIIF manifest unavailable', result.status || 'network error');
}

/**
 * Whether a parsed IIIF resource has anything for UV to display.
 *
 * Presentation 3 lists canvases on `items`; 2.x nests them under
 * `sequences[].canvases`.
 *
 * A collection is taken on trust past its first level: UV resolves the child
 * manifest itself, and counting its canvases would mean another fetch. An
 * empty collection is still rejected, because UV alerts on one.
 *
 * @param {object} manifest - Parsed IIIF resource.
 * @returns {boolean}
 */
function hasDisplayableContent(manifest) {
  if (!manifest || typeof manifest !== 'object') {
    return false;
  }

  const type = manifest.type || manifest['@type'] || '';
  if (typeof type === 'string' && type.includes('Collection')) {
    return [manifest.items, manifest.manifests, manifest.collections].some(
      (children) => Array.isArray(children) && children.length > 0
    );
  }

  if (Array.isArray(manifest.items)) {
    return manifest.items.some((item) => item && item.type === 'Canvas');
  }

  if (Array.isArray(manifest.sequences)) {
    return manifest.sequences.some(
      (sequence) => sequence && Array.isArray(sequence.canvases) && sequence.canvases.length > 0
    );
  }

  return false;
}

/**
 * Prefetches the manifest so we can branch on status/body before UV loads it.
 * Treats non-OK responses, non-JSON bodies (e.g. login HTML at 200) and
 * manifests with no canvases as failure, so UV never mounts on nothing.
 *
 * Checks the shape UV depends on, not that the manifest is valid IIIF.
 *
 * @param {string} manifestUrl
 * @returns {Promise<ManifestFetchResult>}
 */
async function fetchManifest(manifestUrl) {
  let response;

  try {
    response = await fetch(manifestUrl, {
      credentials: 'same-origin'
    });
  } catch {
    return { ok: false, status: 0, reason: 'network' };
  }

  if (!response.ok) {
    return { ok: false, status: response.status, reason: 'status' };
  }

  const contentType = response.headers.get('content-type') || '';
  if (!contentType.includes('json')) {
    console.warn('IIIF manifest response was not JSON', contentType || '(no content-type)');
    return { ok: false, status: response.status, reason: 'parse' };
  }

  let manifest;

  try {
    manifest = await response.json();
  } catch {
    console.warn('IIIF manifest response could not be parsed as JSON');
    return { ok: false, status: response.status, reason: 'parse' };
  }

  if (!hasDisplayableContent(manifest)) {
    return { ok: false, status: response.status, reason: 'empty' };
  }

  return { ok: true, status: response.status };
}

/**
 * Full pixel size of the image UV has open.
 * That size is already on the OpenSeadragon viewer UV created while loading
 * the image. The canvas in these manifests does not carry width or height.
 *
 * @param {object} uv - Instance returned by `UV.init`.
 * @returns {{width: number, height: number}|null} `null` when no image is open.
 */
function getFullImageDimensions(uv) {
  const extension = uv.assignedContentHandler && uv.assignedContentHandler.extension;
  const viewer = extension && typeof extension.getViewer === 'function' ? extension.getViewer() : null;
  const image = viewer && viewer.world && viewer.world.getItemAt(0);

  if (!image || typeof image.getContentSize !== 'function') {
    return null;
  }

  const size = image.getContentSize();

  return {
    width: size.x,
    height: size.y
  };
}

/**
 * UV configuration overrides that differ from shipped defaults (footer chrome, one-up paging, etc.).
 *
 * @type {object}
 */
const UV_FOOTER_BUTTONS = {
  downloadEnabled: false,
  shareEnabled: false,
  openEnabled: false,
  moreInfoEnabled: false
};

const showInfoTitle = 'Show info';

const UV_CONFIG = {
  options: {
    // Auth details TBC once implemented with backend
    // authAPIVersion: 1,
    // tokenStorage: 'session',
    pagingEnabled: false,
    dropEnabled: false,
    saveUserSettings: false,
    searchWithinEnabled: false,
  },
  modules: {
    contentLeftPanel: {
      options: {
        // panelExpandedWidth: 400,
        // oneColThumbWidth: 220
      }
    },
    pagingHeaderPanel: {
      options: {
        modeOptionsEnabled: false
      }
    },
    moreInfoRightPanel: {
      content: {
        title: showInfoTitle
      }
    },
    openSeadragonCenterPanel: {
      options: {
        subtitleEnabled: false,
        autoHideControls: false,
        // cross-origin fix
        // Needs UV PR #1920 to be merged before this can be used
        drawer: 'canvas'
      }
    },
    downloadDialogue: {
      options: {
        selectionEnabled: false
      }
    },
    footerPanel: { options: UV_FOOTER_BUTTONS },
    searchFooterPanel: { options: UV_FOOTER_BUTTONS },
    mobileFooterPanel: { options: UV_FOOTER_BUTTONS }
  }
};

/**
 * Requests the Universal Viewer stylesheet, which is kept out of the page's
 * render-blocking CSS because nothing in it applies until UV mounts.
 * Resolves once the sheet has applied so UV never paints unstyled; rejects if
 * it cannot be loaded, which puts the page back on the static fallback.
 *
 * @param {string|null} href - URL from `data-uv-stylesheet`.
 * @returns {Promise<void>}
 */
function loadViewerStylesheet(href) {
  if (!href) {
    return Promise.reject(new Error('No Universal Viewer stylesheet URL'));
  }

  const existing = document.querySelector('link[data-uv-stylesheet]');
  if (existing) {
    return Promise.resolve();
  }

  return new Promise((resolve, reject) => {
    const link = document.createElement('link');
    link.rel = 'stylesheet';
    link.href = href;
    link.setAttribute('data-uv-stylesheet', '');
    link.addEventListener('load', () => resolve());
    link.addEventListener('error', () => {
      link.remove();
      reject(new Error('Universal Viewer stylesheet failed to load'));
    });
    document.head.appendChild(link);
  });
}

/**
 * Loads Universal Viewer as a separate Webpack chunk from the npm package.
 * `init` restores the static fallback if this chunk fails to load.
 *
 * @returns {Promise<UniversalViewerModule>}
 */
function loadUniversalViewer() {
  return import(/* webpackChunkName: "universalviewer" */ 'universalviewer');
}

/**
 * Builds the small icon that sits beside a panel name in the toolbar.
 * Uses the same Font Awesome classes as the rest of the site.
 *
 * @param {'contents'|'info'} kind
 * @returns {HTMLElement}
 */
function panelToggleIcon(kind) {
  const icon = document.createElement('i');
  icon.className = kind === 'contents' ? 'fa-solid fa-list' : 'fa-solid fa-circle-info';
  icon.setAttribute('aria-hidden', 'true');

  return icon;
}

/**
 * Moves focus and shows the site focus ring. UV then shifts focus again
 * after its panel animation, so callers wait until that has finished.
 *
 * @param {HTMLElement} element
 * @returns {void}
 */
function moveFocus(element) {
  document.querySelectorAll('.tna-uv-panel-focus').forEach((node) => {
    node.classList.remove('tna-uv-panel-focus');
  });
  element.classList.add('tna-uv-panel-focus');

  try {
    element.focus({ focusVisible: true });
  } catch (error) {
    element.focus();
  }
}

/**
 * Places focus at the start of an open panel so the next Tab stays inside it.
 *
 * @param {HTMLElement} panel
 * @returns {void}
 */
function focusOpenPanel(panel) {
  const heading = panel.querySelector('.top .title');

  if (heading instanceof HTMLElement) {
    heading.setAttribute('tabindex', '-1');
    moveFocus(heading);
    return;
  }

  const main = panel.querySelector('.main');

  if (main instanceof HTMLElement) {
    if (!main.hasAttribute('tabindex')) {
      main.setAttribute('tabindex', '-1');
    }
    moveFocus(main);
  }
}

/**
 * UV focuses its own chevron after a panel animates. Wait that out, then
 * put focus on the opened heading or back on the toolbar button that remains
 * visible once the panel has closed.
 *
 * @param {HTMLElement} panel
 * @param {HTMLButtonElement} toolbarButton
 * @param {boolean} opened
 * @returns {void}
 */
function placePanelFocus(panel, toolbarButton, opened) {
  window.setTimeout(() => {
    if (opened) {
      focusOpenPanel(panel);
      return;
    }

    moveFocus(toolbarButton);
  }, 500);
}

/**
 * Follows the toolbar button, the rail chevrons, and the sideways label.
 *
 * @param {HTMLElement} panel
 * @param {HTMLButtonElement} toolbarButton
 * @returns {void}
 */
function watchPanelFocus(panel, toolbarButton) {
  panel.addEventListener('click', (event) => {
    const control = event.target instanceof Element
      ? event.target.closest('.expandButton, .collapseButton, .closed > .title')
      : null;

    if (!(control instanceof HTMLElement) || !panel.contains(control)) {
      return;
    }

    const opened = control.classList.contains('expandButton') || control.classList.contains('title');
    placePanelFocus(panel, toolbarButton, opened);
  });
}

/**
 * The sideways rail label is a visual hint. The toolbar button is the name
 * people read and tab to, so the rail copy stays out of the accessibility tree.
 *
 * @param {HTMLElement} panel
 * @returns {void}
 */
function quietClosedLabel(panel) {
  const label = panel.querySelector('.closed > .title');

  if (label instanceof HTMLElement) {
    label.setAttribute('aria-hidden', 'true');
  }
}

/**
 * Presses the panel's own expand or collapse control.
 *
 * @param {HTMLElement} panel
 * @returns {void}
 */
function toggleViewerPanel(panel) {
  const open = panel.classList.contains('open');
  const target = panel.querySelector(open ? '.collapseButton' : '.expandButton');

  if (target instanceof HTMLElement) {
    target.click();
  }
}

/**
 * @param {HTMLButtonElement} button
 * @param {HTMLElement} panel
 * @returns {void}
 */
function syncPanelToggle(button, panel) {
  const open = panel.classList.contains('open');
  button.setAttribute('aria-expanded', open ? 'true' : 'false');
}

/**
 * Adds a horizontal Contents / Show info button for a side panel.
 *
 * @param {HTMLElement} panel
 * @param {'contents'|'info'} kind
 * @returns {HTMLButtonElement}
 */
function createPanelToggle(panel, kind) {
  const button = document.createElement('button');
  button.type = 'button';
  button.className = `tna-uv-panel-toggle tna-uv-panel-toggle--${kind}`;

  const label = panel.querySelector('.closed .title');
  const text = document.createElement('span');
  text.textContent = (label && label.textContent.trim()) || (kind === 'contents' ? 'Contents' : showInfoTitle);

  button.append(panelToggleIcon(kind), text);
  button.addEventListener('click', () => {
    toggleViewerPanel(panel);
  });
  syncPanelToggle(button, panel);

  return button;
}

/**
 * Adds icon-and-text buttons for the side panels. The rail keeps its
 * chevron and sideways label as a visual hint. Waits until UV has built both.
 *
 * @param {HTMLElement} root
 * @returns {void}
 */
function addPanelToggleButtons(root) {
  const attach = () => {
    const header = root.querySelector('.headerPanel .rightOptions');
    const left = root.querySelector('.leftPanel');
    const right = root.querySelector('.rightPanel');

    if (!header || !left || !right) {
      return false;
    }

    if (header.querySelector('.tna-uv-panel-toggles')) {
      return true;
    }

    const group = document.createElement('div');
    group.className = 'tna-uv-panel-toggles';

    quietClosedLabel(left);
    quietClosedLabel(right);

    const contents = createPanelToggle(left, 'contents');
    const info = createPanelToggle(right, 'info');
    group.append(contents, info);
    header.prepend(group);
    watchPanelFocus(left, contents);
    watchPanelFocus(right, info);

    const observer = new MutationObserver(() => {
      syncPanelToggle(contents, left);
      syncPanelToggle(info, right);
    });
    observer.observe(left, { attributes: true, attributeFilter: ['class'] });
    observer.observe(right, { attributes: true, attributeFilter: ['class'] });

    return true;
  };

  if (attach()) {
    return;
  }

  const observer = new MutationObserver(() => {
    if (attach()) {
      observer.disconnect();
    }
  });
  observer.observe(root, { childList: true, subtree: true });
}

/**
 * Initialises Universal Viewer with the IIIF URL adapter and host config overrides.
 * The adapter reads `#?cv=` for the opening canvas and writes it back on change.
 *
 * @param {UvEnhanceElements} elements
 * @param {UniversalViewerModule} universalViewer
 * @returns {void}
 */
function mountUniversalViewer(elements, universalViewer) {
  // Writable adapter so bindTo can update #?cv=… on canvas change.
  const urlAdapter = new universalViewer.IIIFURLAdapter();
  const initialData = {
    iiifManifestId: elements.manifestUrl,
    embedded: true
  };

  const uv = universalViewer.init('uv-enhanced', urlAdapter.getInitialData(initialData));

  uv.on('configure', (args) => {
    args.cb(UV_CONFIG);
  });

  uv.on('openseadragonExtension.open', () => {
    console.log(getFullImageDimensions(uv));
  });

  urlAdapter.bindTo(uv);
  keepViewerSizeInSync(elements.mount);
  addPanelToggleButtons(elements.mount);
}

/**
 * UV copies the mount's offsetHeight onto an inner stage, and only remeasures
 * that on window resize. The cookie banner is in normal flow on a viewport-tall
 * page, so accepting or hiding it changes the mount height without a resize.
 *
 * @param {HTMLElement} container
 * @returns {void}
 */
function keepViewerSizeInSync(container) {
  if (typeof ResizeObserver === 'undefined') {
    return;
  }

  let frame = 0;
  let width = container.offsetWidth;
  let height = container.offsetHeight;

  const observer = new ResizeObserver(() => {
    const nextWidth = container.offsetWidth;
    const nextHeight = container.offsetHeight;

    if (nextWidth === width && nextHeight === height) {
      return;
    }

    width = nextWidth;
    height = nextHeight;
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(() => {
      window.dispatchEvent(new Event('resize'));
    });
  });

  observer.observe(container);
}

/**
 * Entry point: hide the fallback, load UV, prefetch the manifest, then mount.
 * If this script never loads, the fallback stays visible. If the UV chunk fails, restore it.
 *
 * @returns {Promise<void>}
 */
async function init() {
  const elements = getElements();
  if (!elements) {
    return;
  }

  // Hide before loading UV / prefetching so the static viewer does not flash.
  beginEnhancement(elements);

  let universalViewer;

  try {
    // Both requests start together: the stylesheet is a fraction of the size
    // of the UV chunk, so it lands well before UV is ready to mount.
    [, universalViewer] = await Promise.all([
      loadViewerStylesheet(elements.stylesheetUrl),
      loadUniversalViewer()
    ]);
  } catch (error) {
    console.warn(error.message || error);
    restoreFallback(elements);
    return;
  }

  if (typeof universalViewer.init !== 'function' || typeof universalViewer.IIIFURLAdapter !== 'function') {
    restoreFallback(elements);
    return;
  }

  const result = await fetchManifest(elements.manifestUrl);
  if (!result.ok) {
    handleManifestFailure(elements, result);
    return;
  }

  mountUniversalViewer(elements, universalViewer);
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', init);
} else {
  init();
}
