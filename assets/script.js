// Index both build channels so release downloads always import their own variant.
const obtainXLinks = new Map();
(function () {
  const patchpile = "mahfujarr/patchpile";
  function app(id, name, brand, asset = brand, repo = patchpile, options = {}) {
    return {
      id, name,
      url: `https://github.com/${repo}`,
      author: repo.split("/")[0],
      preferredApkIndex: 0,
      overrideSource: repo === "bikram-agarwal/ObtainX" ? null : "GitHub",
      additionalSettings: JSON.stringify({
        includePrereleases: true,
        fallbackToOlderReleases: true,
        sortMethodChoice: "date",
        enableVirusTotalScan: true,
        versionStringSource: repo === patchpile ? "releaseTitle" : "default",
        releaseTitleAsVersion: repo === patchpile,
        versionDetection: repo === patchpile ? "pseudo" : "auto",
        versionExtractionRegEx: repo === patchpile
          ? String.raw`([0-9]+\.[0-9]+\.[0-9]+\.[0-9]+)` : "",
        matchGroupToUse: repo === patchpile ? "$1" : "",
        filterReleaseTitlesByRegEx: brand ? `.*${brand}.*` : "",
        apkFilterRegEx: brand ? `.*${asset}.*` : asset,
        autoApkFilterByArch: true,
        ...options,
      }),
    };
  }

  const packages = {
    "youtube-stable": ["app.morphe.android.youtube", "YouTube"],
    "yt-music-stable": ["app.morphe.android.apps.youtube.music", "YT Music"],
    gphotos: ["app.morphe.android.apps.photos", "Photos"],
    "instagram-hush-instagram": ["com.instagram.android", "Instagram"],
    "facebook-hush-facebook": ["com.facebook.katana", "Facebook"],
    "messenger-hush-messenger": ["com.facebook.orca", "Messenger"],
  };
  const microG = app("app.revanced.android.gms", "MicroG RE", "",
      String.raw`^microg-\d+\.\d+\.\d+(?:-dev\.\d+)?-icon-arm64-v8a\.apk$`,
      "MorpheApp/MicroG-RE", {
        useLatestAssetDateAsReleaseDate: true,
        appName: "MicroG-RE",
        appAuthor: "MorpheApp",
      });
  const obtainX = app("dev.bikram.obtainx", "ObtainX", "", "fdroid", "bikram-agarwal/ObtainX",
      { includePrereleases: false, invertAPKFilter: true });
  const singleLink = entry => "obtainium://app/" + encodeURIComponent(JSON.stringify(entry));
  document.getElementById("obtainx-microg").href = singleLink(microG);
  document.getElementById("obtainx-self").href = singleLink(obtainX);
  const bulk = document.getElementById("obtainx-import");
  // The export tracks Morphe Dev. Keep stable releases isolated from Dev.
  const sourceOptions = {
    morphe: { includePrereleases: false, filterReleaseTitlesByRegEx: ".*-morphe$" },
    "hush-instagram": { includePrereleases: false, detectionDateAsReleaseDate: true },
  };
  const cards = [...document.querySelectorAll(".app")].filter(card => packages[card.dataset.assetMatch]);
  const imports = cards.map(card => {
    const [id, name] = packages[card.dataset.assetMatch];
    const variants = [card, ...card.querySelectorAll(".exp-item")];
    const entries = variants.map(variant => {
      const { patchSource, assetMatch } = variant.dataset;
      const asset = assetMatch === "yt-music-experimental" ? "yt-music"
        : patchSource.startsWith("hush-") ? patchSource : assetMatch;
      const entry = app(id, name, patchSource, asset, patchpile, sourceOptions[patchSource]);
      obtainXLinks.set(assetMatch, singleLink(entry));
      return entry;
    });
    return () => card.dataset.buildState === "experimental" ? entries[1] : entries[0];
  });

  function refreshLinks() {
    const apps = [...imports.map(getEntry => getEntry()), microG];
    bulk.href = "obtainium://apps/" + encodeURIComponent(JSON.stringify(apps));
    bulk.querySelector("span").textContent = "Import all " + apps.length + " in ObtainX";
  }
  refreshLinks();
  document.addEventListener("buildchange", refreshLinks);
})();

// --- Theme Handling Control ---
(function () {
  const root = document.documentElement;
  const toggle = document.getElementById("theme-toggle");
  const metaTheme = document.querySelector('meta[name="theme-color"]');

  function applyMetaColor(theme) {
    metaTheme.setAttribute("content", theme === "dark" ? "#08111f" : "#f7f7f7");
  }
  applyMetaColor(root.getAttribute("data-theme"));

  toggle.addEventListener("click", () => {
    const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
    root.setAttribute("data-theme", next);
    localStorage.setItem("patchpile-theme", next);
    applyMetaColor(next);
  });
})();

// --- Shared Toast Utility ---
let toastTimer = null;
function showToast(message, duration = 4500) {
  const toast = document.getElementById("notif-toast");
  if (!toast) return;
  toast.textContent = message;
  toast.classList.add("show");
  if (toastTimer) clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    toast.classList.remove("show");
  }, duration);
}

// --- Release Management and APIs ---
(function () {
  const releaseCards = document.querySelectorAll(
    "[data-repo][data-patch-source][data-asset-match]",
  );

  document.querySelectorAll(".changelog-link").forEach((link) => {
    link.hidden = true;
  });

  function setAppChangelogOpen(app, open) {
    app?.querySelectorAll(".changelog-menu").forEach((menu) => {
      menu.open = open;
    });
  }

  document.querySelectorAll(".app").forEach((app) => {
    app.querySelectorAll(".changelog-menu > summary").forEach((summary) => {
      summary.addEventListener("click", (event) => {
        event.preventDefault();
        const menu = summary.parentElement;
        setAppChangelogOpen(app, !menu.open);
      });
    });
  });

  document.querySelectorAll(".build-variant-btn").forEach((button) => {
    button.addEventListener("click", () => {
      const app = button.closest(".app");
      if (!app) return;

      const experimentalMenu = app?.querySelector(".exp-menu");
      const selectedBuild = button.dataset.build;
      if (!selectedBuild) return;

      const changelogOpen = [...app.querySelectorAll(".changelog-menu")].some(
        (menu) => menu.open,
      );
      app.dataset.buildState = selectedBuild;
      app.dispatchEvent(new Event("buildchange", { bubbles: true }));
      if (selectedBuild === "experimental") {
        if (experimentalMenu) {
          experimentalMenu.open = true;
          experimentalMenu.setAttribute("open", "");
        }
      } else {
        if (experimentalMenu) {
          experimentalMenu.open = false;
          experimentalMenu.removeAttribute("open");
        }
      }
      setAppChangelogOpen(app, changelogOpen);
      app.querySelectorAll(".build-variant-btn").forEach((variantButton) => {
        variantButton.setAttribute(
          "aria-pressed",
          String(variantButton.dataset.build === selectedBuild),
        );
      });
    });
  });

  setTimeout(() => {
    const el = document.getElementById("last-sync-date");
    if (el && (el.textContent === "checking…" || !el.textContent)) {
      el.textContent = "see GitHub";
    }
  }, 6000);

  function formatBytes(bytes) {
    if (!bytes) return "";
    return "Size: " + (bytes / (1024 * 1024)).toFixed(1) + " MB";
  }

  function formatBuiltAt(iso) {
    const d = new Date(iso);
    if (isNaN(d.getTime())) return "recent";
    const datePart = d
      .toLocaleDateString("en-GB", {
        day: "2-digit",
        month: "short",
        year: "numeric",
      })
      .replace(",", "");
    const timePart = d.toLocaleTimeString("en-US", {
      hour: "2-digit",
      minute: "2-digit",
    });
    return ` ${timePart}, ${datePart}`;
  }

  function formatHoursAgo(iso) {
    const d = new Date(iso);
    if (isNaN(d.getTime())) return "";
    const diffMs = Math.max(0, Date.now() - d.getTime());
    const diffMins = Math.floor(diffMs / 60000);
    if (diffMins < 1) return "just now";
    if (diffMins < 60) {
      return diffMins === 1 ? "1 minute ago" : `${diffMins} minutes ago`;
    }
    const hours = Math.floor(diffMins / 60);
    if (hours === 1) return "1 hour ago";
    if (hours < 48) return `${hours} hours ago`;
    const days = Math.floor(hours / 24);
    if (days === 1) return "yesterday";
    return `${days} days ago`;
  }

  let rateLimitRemaining = null;
  let rateLimitTriggered = false;
  let rateLimitResetAt = null;
  let rateLimitTimer = null;
  let localManifest = null;

  function formatCountdown(ms) {
    const totalSeconds = Math.max(0, Math.ceil(ms / 1000));
    const minutes = Math.floor(totalSeconds / 60);
    const seconds = totalSeconds % 60;
    return `${minutes}m ${seconds}s`;
  }

  function showTopWarning(message) {
    const warningEl = document.getElementById("top-warning");
    if (!warningEl) return;
    warningEl.textContent = message;
    warningEl.hidden = false;
  }

  function hideTopWarning() {
    const warningEl = document.getElementById("top-warning");
    if (!warningEl) return;
    warningEl.textContent = "";
    warningEl.hidden = true;
  }

  function updateRateLimitWarning() {
    const warningEl = document.getElementById("top-warning");
    if (!warningEl || !rateLimitResetAt) return;

    const remainingMs = rateLimitResetAt - Date.now();
    if (remainingMs <= 0) {
      hideTopWarning();
      rateLimitResetAt = null;
      rateLimitTriggered = false;
      if (rateLimitTimer) {
        clearInterval(rateLimitTimer);
        rateLimitTimer = null;
      }
      location.reload();
      return;
    }

    const resetTime = new Date(rateLimitResetAt).toLocaleTimeString([], {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });

    showTopWarning(
      `⚠ GitHub API rate limit reached. Direct links may be unavailable until ${resetTime} (${formatCountdown(remainingMs)} remaining).`,
    );
  }

  function startRateLimitCountdown(resetEpochSeconds) {
    if (!resetEpochSeconds) return;

    rateLimitResetAt = Number(resetEpochSeconds) * 1000;
    if (rateLimitTimer) clearInterval(rateLimitTimer);

    updateRateLimitWarning();
    rateLimitTimer = setInterval(() => {
      updateRateLimitWarning();
    }, 1000);
  }

  async function getLocalManifest(forceFresh = false) {
    if (!localManifest || forceFresh) {
      const cacheBust = forceFresh ? `?t=${Date.now()}` : "";

      // If a hard refresh is requested (e.g. Refresh button), fetch directly via GitHub Contents API
      // to bypass Fastly's 5-minute CDN cache on raw.githubusercontent.com
      if (forceFresh) {
        try {
          const apiRes = await fetch(
            "https://api.github.com/repos/mahfujarr/patchpile/contents/assets/releases.json",
            {
              headers: { Accept: "application/vnd.github.raw+json" },
              cache: "no-store",
            },
          );
          if (apiRes.ok) {
            localManifest = await apiRes.json();
            return localManifest;
          }
        } catch (_) {}
      }

      try {
        const manifestRes = await fetch(
          `https://raw.githubusercontent.com/mahfujarr/patchpile/main/assets/releases.json${cacheBust}`,
          {
            cache: forceFresh ? "reload" : "no-store",
          },
        );
        if (manifestRes.ok) {
          localManifest = await manifestRes.json();
          return localManifest;
        }
      } catch (_) {}

      const localRes = await fetch(`./assets/releases.json${cacheBust}`, {
        cache: forceFresh ? "reload" : "no-store",
      });
      if (!localRes.ok) throw new Error(`HTTP ${localRes.status}`);
      localManifest = await localRes.json();
    }
    return localManifest;
  }

  async function getReleasesList(repo, forceFresh = false) {
    const manifest = await getLocalManifest(forceFresh);
    const manifestReleases = manifest?.repos?.[repo];
    if (!Array.isArray(manifestReleases)) {
      throw new Error("Release manifest has no data for this repository");
    }
    return manifestReleases;
  }

  function pickLatestMatchingRelease(releases, patchSource) {
    const src = String(patchSource || "").toLowerCase();
    return (releases || [])
      .filter(
        (r) =>
          !r.draft &&
          r.tag_name &&
          r.tag_name.toLowerCase().endsWith(`-${src}`),
      )
      .sort((a, b) => {
        const aTime = Date.parse(a.published_at || a.created_at || 0);
        const bTime = Date.parse(b.published_at || b.created_at || 0);
        return bTime - aTime;
      });
  }

  const qrDialog = document.getElementById("qr-dialog");
  const qrLink = document.getElementById("qr-link");
  const qrCopy = document.getElementById("qr-copy");

  function addDownloadOptions(link, name) {
    if (!window.qrcode || !qrDialog.showModal || link.nextElementSibling?.classList.contains("qr-trigger")) return;
    const button = document.getElementById("qr-trigger").content.firstElementChild.cloneNode(true);
    const menu = document.getElementById("download-options").content.firstElementChild.cloneNode(true);
    const filename = new URL(link.href).pathname.split("/").pop();
    const entry = [...obtainXLinks].find(([match]) => filename.includes(match));
    const importLink = menu.querySelector("a");
    if (entry) importLink.href = entry[1];
    else importLink.remove();

    button.title = `Download options for ${name}`;
    button.setAttribute("aria-label", button.title);
    button.popoverTargetElement = menu;
    const dismiss = () => menu.hidePopover();
    menu.addEventListener("toggle", event => {
      if (event.newState === "open") {
        window.addEventListener("scroll", dismiss, true);
        window.addEventListener("resize", dismiss);
      } else {
        window.removeEventListener("scroll", dismiss, true);
        window.removeEventListener("resize", dismiss);
      }
    });
    menu.addEventListener("beforetoggle", event => {
      if (event.newState !== "open") return;
      const rect = button.getBoundingClientRect();
      menu.style.right = Math.max(8, innerWidth - rect.right) + "px";
      const above = innerHeight - rect.bottom < 120 && rect.top > 120;
      menu.style.top = above ? "auto" : rect.bottom + 6 + "px";
      menu.style.bottom = above ? innerHeight - rect.top + 6 + "px" : "auto";
    });
    importLink.addEventListener("click", () => menu.hidePopover());
    menu.querySelector("button").addEventListener("click", () => {
      menu.hidePopover();
      button.focus({ preventScroll: true });
      const url = new URL(link.href);
      if (url.protocol !== "https:" || !url.pathname.endsWith(".apk")) return;
      document.getElementById("qr-title").textContent = name;
      document.getElementById("qr-file").textContent = url.pathname.split("/").pop();
      qrLink.value = url.href;
      qrLink.hidden = true;
      qrCopy.textContent = "Copy link";

      const code = window.qrcode(0, "M");
      code.addData(url.href);
      code.make();
      const canvas = document.getElementById("qr-image");
      const count = code.getModuleCount();
      // Include a four-module white border in both themes.
      canvas.width = canvas.height = (count + 8) * 6;
      const ctx = canvas.getContext("2d");
      ctx.fillStyle = "#fff";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.fillStyle = "#000";
      for (let row = 0; row < count; row++) {
        for (let col = 0; col < count; col++) {
          if (code.isDark(row, col)) ctx.fillRect((col + 4) * 6, (row + 4) * 6, 6, 6);
        }
      }
      qrDialog.showModal();
    });
    link.after(button, menu);
  }

  qrCopy.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(qrLink.value);
      qrCopy.textContent = "Link copied";
    } catch {
      qrLink.hidden = false;
      qrLink.select();
      qrCopy.textContent = "Press Ctrl+C or ⌘C to copy";
    }
  });
  qrDialog.addEventListener("click", (event) => {
    if (event.target !== qrDialog) return;
    const box = qrDialog.getBoundingClientRect();
    if (event.clientX < box.left || event.clientX > box.right ||
        event.clientY < box.top || event.clientY > box.bottom) qrDialog.close();
  });

  function pickApkAsset(release, match) {
    if (!release) return null;
    const assets = release.assets || [];
    const normalized = String(match || "").toLowerCase();
    return (
      assets.find((a) => {
        const name = String(a.name || "").toLowerCase();
        return name.endsWith(".apk") && name.includes(normalized);
      }) || null
    );
  }

  function updateChangelog(card, upstreamRelease) {
    const contentEl = card.querySelector(".changelog-content");
    const linkEl = card.querySelector(".changelog-link");
    const versionEl = card.querySelector(".app-version, .exp-version");
    if (!contentEl) return;

    const patchTag = upstreamRelease?.tag_name;
    if (versionEl && patchTag) {
      let patchVersionEl = versionEl.querySelector(".p-num");
      if (!patchVersionEl) {
        patchVersionEl = document.createElement("span");
        patchVersionEl.className = "p-num";
        versionEl.append(patchVersionEl);
      }
      patchVersionEl.textContent = "Patch: " + patchTag;
    }

    if (!upstreamRelease) {
      contentEl.textContent =
        "The upstream changelog is unavailable right now.";
      if (linkEl) linkEl.hidden = true;
      return;
    }

    const notes = String(upstreamRelease.body || "").trim();
    renderChangelog(
      contentEl,
      notes || "No release notes were provided for this build.",
    );
    if (linkEl && upstreamRelease.html_url) {
      linkEl.href = upstreamRelease.html_url;
      linkEl.hidden = false;
    }
  }

  function appendInlineMarkdown(parent, text) {
    const pattern = /(`[^`]+`|\*\*[^*]+\*\*|\[[^\]]+\]\(https?:\/\/[^)]+\))/g;
    let cursor = 0;
    for (const match of text.matchAll(pattern)) {
      if (match.index > cursor)
        parent.append(document.createTextNode(text.slice(cursor, match.index)));
      const token = match[0];
      if (token.startsWith("`")) {
        const code = document.createElement("code");
        code.textContent = token.slice(1, -1);
        parent.append(code);
      } else if (token.startsWith("**")) {
        const strong = document.createElement("strong");
        strong.textContent = token.slice(2, -2);
        parent.append(strong);
      } else {
        const linkMatch = token.match(/^\[([^\]]+)\]\((https?:\/\/[^)]+)\)$/);
        if (linkMatch) {
          const link = document.createElement("a");
          link.href = linkMatch[2];
          link.target = "_blank";
          link.rel = "noopener";
          link.textContent = linkMatch[1];
          parent.append(link);
        }
      }
      cursor = match.index + token.length;
    }
    parent.append(document.createTextNode(text.slice(cursor)));
  }

  function renderChangelog(contentEl, markdown) {
    contentEl.replaceChildren();
    const lines = markdown.split(/\r?\n/);
    let list = null;
    for (const line of lines) {
      const listMatch = line.match(/^\s*[-*]\s+(.+)$/);
      if (listMatch) {
        if (!list) {
          list = document.createElement("ul");
          contentEl.append(list);
        }
        const item = document.createElement("li");
        appendInlineMarkdown(item, listMatch[1]);
        list.append(item);
        continue;
      }
      list = null;
      if (!line.trim()) continue;
      const headingMatch = line.match(/^#{1,3}\s+(.+)$/);
      const paragraph = document.createElement(headingMatch ? "h4" : "p");
      appendInlineMarkdown(
        paragraph,
        headingMatch ? headingMatch[1] : line.trim(),
      );
      contentEl.append(paragraph);
    }
  }

  // --- What's New Section Engine ---
  function getAppIconHtml(appType) {
    switch (appType) {
      case "yt":
        return `<div class="icon yt" aria-hidden="true"><svg viewBox="0 0 24 24" fill="#ff0000"><path d="M23.498 6.186a3.016 3.016 0 0 0-2.122-2.136C19.505 3.545 12 3.545 12 3.545s-7.505 0-9.377.505A3.017 3.017 0 0 0 .502 6.186C0 8.07 0 12 0 12s0 3.93.502 5.814a3.016 3.016 0 0 0 2.122 2.136c1.871.505 9.376.505 9.376.505s7.505 0 9.377-.505a3.015 3.015 0 0 0 2.122-2.136C24 15.93 24 12 24 12s0-3.93-.502-5.814z"/><path d="M9.545 15.568V8.432L15.818 12l-6.273 3.568Z" fill="#ffffff"/></svg></div>`;
      case "ytm":
        return `<div class="icon ytm" aria-hidden="true"><svg viewBox="0 0 24 24" fill="#ff0000"><path d="M12 0C5.376 0 0 5.376 0 12s5.376 12 12 12 12-5.376 12-12S18.624 0 12 0zm0 19.104c-3.924 0-7.104-3.18-7.104-7.104S8.076 4.896 12 4.896s7.104 3.18 7.104 7.104-3.18 7.104-7.104 7.104zm0-13.332c-3.432 0-6.228 2.796-6.228 6.228S8.568 18.228 12 18.228s6.228-2.796 6.228-6.228S15.432 5.772 12 5.772z"/><path d="m9.684 15.54 6.132-3.54-6.132-3.54v7.08Z" fill="#ffffff"/></svg></div>`;
      case "ig":
        return `<div class="icon ig" aria-hidden="true"><svg viewBox="0 0 24 24"><defs><linearGradient id="wn-ig-grad" x1="3" y1="21" x2="21" y2="3" gradientUnits="userSpaceOnUse"><stop stop-color="#ffdc80"/><stop offset=".35" stop-color="#fcaf45"/><stop offset=".65" stop-color="#e1306c"/><stop offset="1" stop-color="#833ab4"/></linearGradient></defs><rect x="2.5" y="2.5" width="19" height="19" rx="5.5" fill="url(#wn-ig-grad)"/><rect x="6.5" y="6.5" width="11" height="11" rx="3.5" fill="none" stroke="#ffffff" stroke-width="1.8"/><circle cx="12" cy="12" r="2.7" fill="none" stroke="#ffffff" stroke-width="1.8"/><circle cx="17.2" cy="6.8" r="1.1" fill="#ffffff"/></svg></div>`;
      case "gph":
        return `<div class="icon gph" aria-hidden="true"><img src="https://www.gstatic.com/images/branding/product/2x/photos_96dp.png" alt="" /></div>`;
      case "fb":
        return `<div class="icon fb" aria-hidden="true"><svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="12" fill="#1877f2"/><path d="M16.671 15.469l.532-3.47h-3.328v-2.25c0-.949.465-1.874 1.956-1.874h1.514V4.922s-1.374-.235-2.686-.235c-2.741 0-4.533 1.662-4.533 4.669v2.002H7.078v3.47h3.047v8.385a12.18 12.18 0 0 0 3.75 0v-8.385h2.796z" fill="#ffffff"/></svg></div>`;
      case "msg":
        return `<div class="icon msg" aria-hidden="true"><svg viewBox="0 0 800 800"><defs><linearGradient id="wn-msg-grad" x1="0%" y1="100%" x2="100%" y2="0%"><stop offset="0%" stop-color="#0099ff"/><stop offset="60%" stop-color="#a033ff"/><stop offset="100%" stop-color="#ff5280"/></linearGradient></defs><path fill="url(#wn-msg-grad)" d="M400 0C174.7 0 0 165.1 0 388c0 116.6 47.8 217.4 125.6 287 6.5 5.8 10.5 14 10.7 22.8l2.2 71.2a32 32 0 0 0 44.9 28.3l79.4-35c6.7-3 14.3-3.5 21.4-1.6 36.5 10 75.3 15.4 115.8 15.4 225.3 0 400-165.1 400-388S625.3 0 400 0z"/><path fill="#ffffff" d="m159.8 501.5 117.5-186.4a60 60 0 0 1 86.8-16l93.5 70.1a24 24 0 0 0 28.9-.1l126.2-95.8c16.8-12.8 38.8 7.4 27.6 25.3L522.7 484.9a60 60 0 0 1-86.8 16l-93.5-70.1a24 24 0 0 0-28.9.1l-126.2 95.8c-16.8 12.8-38.8-7.3-27.5-25.2z"/></svg></div>`;
      default:
        return `<div class="icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect width="18" height="18" x="3" y="3" rx="2"/><path d="M9 12h6m-3-3v6"/></svg></div>`;
    }
  }

  function parseChangedApps(release) {
    const apps = [];
    const body = release.body || "";
    const lines = body.split(/\r?\n/);
    const lineRegex =
      /[-*]\s*🟢\s*»\s*([^:(]+)(?:\s*\(([^)]+)\))?:\s*\[`?([^`\]]+)`?\]\((https?:\/\/[^\s)]+)\)/;

    for (const line of lines) {
      const match = line.match(lineRegex);
      if (!match) continue;

      const rawName = match[1].trim();
      const arch = (match[2] || "arm64-v8a").trim();
      const version = match[3].replace(/`/g, "").trim();
      const dlUrl = match[4].trim();

      const asset = (release.assets || []).find((a) => {
        if (a.browser_download_url === dlUrl) return true;
        if (version && a.name.includes(version)) return true;
        return false;
      });

      const size = asset ? formatBytes(asset.size) : "";

      let appType = "other";
      const lower = rawName.toLowerCase();
      if (
        lower.includes("music") ||
        lower.includes("yt music") ||
        lower.includes("yt-music")
      ) {
        appType = "ytm";
      } else if (lower.includes("youtube") || lower.includes("yt")) {
        appType = "yt";
      } else if (lower.includes("instagram") || lower.includes("hushgram")) {
        appType = "ig";
      } else if (lower.includes("photo") || lower.includes("gphotos")) {
        appType = "gph";
      } else if (lower.includes("messenger")) {
        appType = "msg";
      } else if (lower.includes("facebook") || lower.includes("hush")) {
        appType = "fb";
      }

      apps.push({
        name: rawName,
        arch,
        version,
        dlUrl,
        size,
        appType,
      });
    }

    if (apps.length === 0 && Array.isArray(release.assets)) {
      for (const asset of release.assets) {
        if (!asset.name.endsWith(".apk")) continue;
        const vMatch = asset.name.match(/v?([\d.]+)(?:-[^-]+)?-arm64/i);
        const version = vMatch ? vMatch[1] : "";
        let rawName = release.name || release.tag_name;
        let appType = "other";
        const lower = asset.name.toLowerCase();
        if (lower.includes("music") || lower.includes("yt-music")) {
          rawName = "YT Music";
          appType = "ytm";
        } else if (lower.includes("youtube")) {
          rawName = "YouTube";
          appType = "yt";
        } else if (lower.includes("instagram")) {
          rawName = "Instagram";
          appType = "ig";
        } else if (lower.includes("photos") || lower.includes("gphotos")) {
          rawName = "Google Photos";
          appType = "gph";
        } else if (lower.includes("messenger")) {
          rawName = "Messenger";
          appType = "msg";
        } else if (lower.includes("facebook")) {
          rawName = "Facebook";
          appType = "fb";
        }

        apps.push({
          name: rawName,
          arch: "arm64-v8a",
          version,
          dlUrl: asset.browser_download_url,
          size: formatBytes(asset.size),
          appType,
        });
      }
    }

    return apps;
  }

  function getReleaseBrand(rel) {
    if (!rel) return "build";
    const tag = rel.tag_name || "";
    const match = tag.match(/^\d+[\d.]*-(.+)$/);
    const raw = match ? match[1].toLowerCase() : tag.toLowerCase();
    return raw;
  }

  let whatsNewListenersAttached = false;
  function setupWhatsNew(releases) {
    const section = document.getElementById("whats-new-section");
    if (!section || !Array.isArray(releases) || releases.length === 0) return;

    const sorted = [...releases].sort((a, b) => {
      const at = Date.parse(a.published_at || a.created_at || 0);
      const bt = Date.parse(b.published_at || b.created_at || 0);
      return bt - at;
    });

    const recentRuns = sorted.slice(0, 5);
    const runsBar = document.getElementById("wn-runs-bar");
    const brandEl = document.getElementById("wn-summary-brand");
    const sepEl = document.getElementById("wn-summary-sep");
    const tagEl = document.getElementById("wn-release-tag");
    const timeEl = document.getElementById("wn-release-time");
    const linkEl = document.getElementById("wn-release-link");
    const appsListEl = document.getElementById("wn-apps-list");
    const patchTagEl = document.getElementById("wn-patch-tag");
    const changelogContentEl = document.getElementById("wn-changelog-content");
    const expandBtn = document.getElementById("wn-expand-btn");
    const upstreamLinkEl = document.getElementById("wn-upstream-link");

    function renderRelease(rel, isLatest) {
      if (!rel) return;

      if (brandEl) {
        brandEl.textContent = getReleaseBrand(rel);
      }
      if (timeEl) {
        const timeStr = formatHoursAgo(rel.published_at || rel.created_at);
        timeEl.textContent = timeStr;
        timeEl.title = formatBuiltAt(rel.published_at || rel.created_at).trim();
        if (sepEl) sepEl.hidden = !timeStr;
      }
      if (linkEl) {
        linkEl.href =
          rel.html_url ||
          `https://github.com/mahfujarr/patchpile/releases/tag/${rel.tag_name}`;
      }

      // Upstream patch version resolution
      const upstream = rel.upstream_release;
      let patchStr = upstream?.tag_name || "";
      if (!patchStr && rel.body) {
        const pMatch = rel.body.match(/Patches:\s*`?([^`\r\n]+)`?/i);
        if (pMatch) {
          const raw = pMatch[1].trim();
          const vMatch =
            raw.match(/patches-([^\s.]+.*)\.mpp/i) ||
            raw.match(/v?(\d+\.\d+[\w.-]*)/i);
          patchStr = vMatch ? "v" + vMatch[1].replace(/^v/, "") : raw;
        }
      }

      if (patchTagEl) {
        if (patchStr) {
          patchTagEl.textContent = "Patches: " + patchStr;
          patchTagEl.hidden = false;
        } else {
          patchTagEl.hidden = true;
        }
      }

      // Changed apps
      const apps = parseChangedApps(rel);

      appsListEl.replaceChildren();

      if (apps.length === 0) {
        const emptyDiv = document.createElement("div");
        emptyDiv.className = "wn-empty";
        emptyDiv.textContent = "No APK assets recorded in this release.";
        appsListEl.append(emptyDiv);
      } else {
        apps.forEach((app) => {
          const item = document.createElement("div");
          item.className = "wn-app-item";

          const left = document.createElement("div");
          left.className = "wn-app-left";

          const iconWrapper = document.createElement("div");
          iconWrapper.innerHTML = getAppIconHtml(app.appType);
          const iconEl = iconWrapper.firstElementChild;
          if (iconEl) left.append(iconEl);

          const info = document.createElement("div");
          info.className = "wn-app-info";

          const nameEl = document.createElement("div");
          nameEl.className = "wn-app-name";
          nameEl.textContent = app.name;
          info.append(nameEl);

          const meta = document.createElement("div");
          meta.className = "wn-app-meta";

          if (app.version) {
            const vSpan = document.createElement("span");
            vSpan.className = "wn-ver";
            vSpan.textContent = "v" + app.version;
            meta.append(vSpan);
          }
          if (app.size) {
            const sSpan = document.createElement("span");
            sSpan.className = "wn-size";
            sSpan.textContent = app.size.replace(/^Size:\s*/i, "");
            meta.append(sSpan);
          }
          info.append(meta);
          left.append(info);
          item.append(left);

          const dlBtn = document.createElement("a");
          dlBtn.className = "wn-app-btn";
          dlBtn.href = app.dlUrl;
          dlBtn.setAttribute("rel", "noopener");
          dlBtn.innerHTML = `
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
              <path d="M12 3v12m0 0 4-4m-4 4-4-4M5 21h14"/>
            </svg>
            <span>Download APK</span>
          `;
          item.append(dlBtn);
          addDownloadOptions(dlBtn, app.name);

          appsListEl.append(item);
        });
      }

      // Changelog
      let upstreamUrl = upstream?.html_url || "";
      if (!upstreamUrl && rel.body) {
        const urlMatch = rel.body.match(
          /\[🔗\s*»\s*Changelog\]\((https?:\/\/[^\s)]+)\)/i,
        );
        if (urlMatch) upstreamUrl = urlMatch[1];
      }
      if (upstreamLinkEl) {
        if (upstreamUrl) {
          upstreamLinkEl.href = upstreamUrl;
          upstreamLinkEl.hidden = false;
        } else {
          upstreamLinkEl.hidden = true;
        }
      }

      const notes =
        upstream?.body || rel.body || "No changelog details available.";
      renderChangelog(changelogContentEl, notes);

      // Expand button visibility check
      if (changelogContentEl) {
        changelogContentEl.classList.remove("expanded");
        if (expandBtn) {
          expandBtn.textContent = "Show more";
          expandBtn.setAttribute("aria-expanded", "false");
        }
        if (section.open) {
          setTimeout(updateExpandBtnVisibility, 60);
          setTimeout(updateExpandBtnVisibility, 200);
        } else {
          updateExpandBtnVisibility();
        }
      }
    }

    function updateExpandBtnVisibility() {
      if (!changelogContentEl || !expandBtn) return;
      const footer = document.getElementById("wn-changelog-footer");
      if (!section.open) {
        expandBtn.style.display = "none";
        if (footer) footer.style.display = "none";
        return;
      }

      const isExpanded = changelogContentEl.classList.contains("expanded");
      if (isExpanded) {
        expandBtn.style.display = "inline-flex";
        expandBtn.textContent = "Show less";
        expandBtn.setAttribute("aria-expanded", "true");
        if (footer) footer.style.display = "flex";
        return;
      }

      // Check if changelog text actually overflows its visible height
      const isOverflowing =
        changelogContentEl.scrollHeight > changelogContentEl.clientHeight + 4;
      if (isOverflowing) {
        expandBtn.style.display = "inline-flex";
        expandBtn.textContent = "Show more";
        expandBtn.setAttribute("aria-expanded", "false");
        if (footer) footer.style.display = "flex";
      } else {
        expandBtn.style.display = "none";
        if (footer) footer.style.display = "none";
      }
    }

    // Recalculate changelog expand button when details unfolds or window resizes
    if (!whatsNewListenersAttached) {
      whatsNewListenersAttached = true;

      section.addEventListener("toggle", () => {
        if (section.open) {
          setTimeout(updateExpandBtnVisibility, 60);
          setTimeout(updateExpandBtnVisibility, 200);
        } else {
          updateExpandBtnVisibility();
        }
      });

      window.addEventListener("resize", () => {
        if (section.open) {
          updateExpandBtnVisibility();
        }
      });

      if (expandBtn && changelogContentEl) {
        expandBtn.addEventListener("click", () => {
          const isExp = changelogContentEl.classList.toggle("expanded");
          expandBtn.textContent = isExp ? "Show less" : "Show more";
          expandBtn.setAttribute("aria-expanded", String(isExp));
        });
      }

      if (runsBar) {
        // Enable smooth drag-to-scroll on runsBar
        let isPointerDown = false;
        let startX = 0;
        let scrollLeft = 0;
        let hasDragged = false;

        runsBar.addEventListener("pointerdown", (e) => {
          if (e.pointerType === "mouse" && e.button !== 0) return;
          isPointerDown = true;
          hasDragged = false;
          startX = e.clientX;
          scrollLeft = runsBar.scrollLeft;
        });

        window.addEventListener("pointermove", (e) => {
          if (!isPointerDown) return;
          const dx = e.clientX - startX;
          if (Math.abs(dx) > 4) {
            hasDragged = true;
            runsBar.scrollLeft = scrollLeft - dx;
          }
        });

        const endPointer = () => {
          isPointerDown = false;
        };
        window.addEventListener("pointerup", endPointer);
        window.addEventListener("pointercancel", endPointer);

        // Prevent accidental pill activation when dragging/swiping
        runsBar.addEventListener(
          "click",
          (e) => {
            if (hasDragged) {
              e.preventDefault();
              e.stopPropagation();
              hasDragged = false;
            }
          },
          true,
        );
      }
    }

    // Populate runs bar switcher
    if (runsBar) {
      runsBar.replaceChildren();
      recentRuns.forEach((rel, index) => {
        const pill = document.createElement("button");
        pill.type = "button";
        pill.className = "wn-run-pill" + (index === 0 ? " active" : "");
        pill.setAttribute("role", "tab");
        pill.setAttribute("aria-selected", String(index === 0));

        if (index === 0) {
          pill.innerHTML = `<span class="live-dot" style="width:5px;height:5px;"></span> ${rel.tag_name}`;
        } else {
          pill.textContent = `${rel.tag_name}`;
        }

        pill.addEventListener("click", () => {
          runsBar.querySelectorAll(".wn-run-pill").forEach((p) => {
            p.classList.remove("active");
            p.setAttribute("aria-selected", "false");
          });
          pill.classList.add("active");
          pill.setAttribute("aria-selected", "true");
          renderRelease(rel, index === 0);
        });

        runsBar.append(pill);
      });
    }

    // Initial render of latest release
    renderRelease(recentRuns[0], true);
  }

  // --- Initialize What's New Section ---
  (async () => {
    try {
      const manifest = await getLocalManifest();
      const releases = manifest?.repos?.["mahfujarr/patchpile"];
      if (Array.isArray(releases) && releases.length > 0) {
        setupWhatsNew(releases);
      }
    } catch (e) {
      console.warn("What's New section failed to initialize:", e);
    }
  })();

  // --- Independent Global Actions Timeline Execution & Next Check Timer ---
  const CI_INTERVAL_MS = 15 * 60 * 1000;
  let nextCheckTimerInterval = null;
  let isFetchingCiRun = false;
  let lastKnownCiRun = null;

  function startNextCheckCountdown(lastRunIso) {
    const timerEl = document.getElementById("next-check-timer");
    if (!timerEl) return;

    if (nextCheckTimerInterval) {
      clearInterval(nextCheckTimerInterval);
      nextCheckTimerInterval = null;
    }

    if (lastRunIso) {
      lastKnownCiRun = lastRunIso;
    }

    const lastRunMs = lastKnownCiRun ? new Date(lastKnownCiRun).getTime() : NaN;

    function getNextCheckTarget() {
      const now = Date.now();
      if (!isNaN(lastRunMs) && lastRunMs > 0) {
        const elapsed = now - lastRunMs;
        if (elapsed < 0) return lastRunMs + CI_INTERVAL_MS;
        const cycles = Math.floor(elapsed / CI_INTERVAL_MS) + 1;
        return lastRunMs + cycles * CI_INTERVAL_MS;
      }
      const d = new Date(now);
      const nextMinute = (Math.floor(d.getMinutes() / 15) + 1) * 15;
      d.setMinutes(nextMinute, 0, 0);
      return d.getTime();
    }

    let targetMs = getNextCheckTarget();

    function updateTimer() {
      const remainingMs = targetMs - Date.now();
      if (remainingMs <= 0) {
        timerEl.textContent = "checking…";
        targetMs = Date.now() + 15000;
        fetchLatestCiRun();
        return;
      }
      const totalSec = Math.floor(remainingMs / 1000);
      const m = Math.floor(totalSec / 60);
      const s = totalSec % 60;
      timerEl.textContent = `${m}m ${s < 10 ? "0" : ""}${s}s`;
    }

    updateTimer();
    nextCheckTimerInterval = setInterval(updateTimer, 1000);
  }

  async function fetchLatestCiRun(forceFresh = false) {
    if (isFetchingCiRun) return;
    isFetchingCiRun = true;
    const el = document.getElementById("last-sync-date");

    try {
      const cacheBust = forceFresh ? `&_t=${Date.now()}` : "";
      const res = await fetch(
        `https://api.github.com/repos/mahfujarr/patchpile/actions/workflows/ci.yml/runs?per_page=1${cacheBust}`,
        {
          cache: forceFresh ? "reload" : "no-store",
        },
      );
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      const latestRun = data?.workflow_runs?.[0];
      const runDate =
        latestRun?.run_started_at ||
        latestRun?.created_at ||
        latestRun?.updated_at;
      if (!runDate) throw new Error("No CI runs found");
      if (el) el.textContent = formatBuiltAt(runDate);
      startNextCheckCountdown(runDate);
    } catch (_) {
      try {
        const manifest = await getLocalManifest(forceFresh);
        const lastSync = manifest?.actions?.last_sync;
        if (lastSync) {
          if (el) el.textContent = formatBuiltAt(lastSync);
          startNextCheckCountdown(lastSync);
          return;
        }
      } catch (e) {}

      if (el && (el.textContent === "checking…" || !el.textContent)) {
        el.textContent = "see GitHub";
      }
      startNextCheckCountdown(null);
    } finally {
      isFetchingCiRun = false;
    }
  }

  startNextCheckCountdown();
  fetchLatestCiRun();

  // --- Application Release Mapping Engine ---
  async function updateAllReleaseCards(forceFresh = false) {
    const repoGroups = {};
    releaseCards.forEach((card) => {
      const repo = card.dataset.repo;
      (repoGroups[repo] = repoGroups[repo] || []).push(card);
    });

    for (const [repo, group] of Object.entries(repoGroups)) {
      let releases;
      try {
        releases = await getReleasesList(repo, forceFresh);
      } catch (e) {
        if (e.message === "GitHub API rate limited") {
          rateLimitTriggered = true;
        } else {
          group.forEach((card) => {
            const dlBtn =
              card.querySelector(":scope > .dl-btn") ||
              card.querySelector(".dl-btn");
            if (dlBtn) {
              dlBtn.textContent = `⚠ ${e.message}`;
              dlBtn.classList.add("error");
            }
            card.querySelector(".f-size")?.remove();
            card.querySelector(".f-built")?.remove();
            card
              .querySelector(".changelog-content")
              ?.replaceChildren("Release notes are unavailable right now.");
          });
        }
        continue;
      }

      group.forEach((card) => {
        const patchSource = card.dataset.patchSource;
        const match = card.dataset.assetMatch;
        let sizeEl = card.querySelector(".f-size");
        let builtEl = card.querySelector(".f-built");
        const versionEl = card.querySelector(".v-num");
        const dlBtn =
          card.querySelector(":scope > .dl-btn") ||
          card.querySelector(".dl-btn");

        const matchedReleases = pickLatestMatchingRelease(
          releases,
          patchSource,
        );
        let data = null;
        let asset = null;

        for (const rel of matchedReleases) {
          const relAsset = pickApkAsset(rel, match);
          if (relAsset) {
            data = rel;
            asset = relAsset;
            break;
          }
        }

        if (!data || !asset) {
          const appParent = card.closest(".app");
          if (dlBtn) {
            dlBtn.textContent = "⚠ Build not found";
            dlBtn.classList.add("error");
          }
          sizeEl?.remove();
          builtEl?.remove();
          card
            .querySelector(".changelog-content")
            ?.replaceChildren("No release notes are available for this build.");
          return;
        }

        // Restore version / size / build elements if they were previously removed
        const versionContainer = card.querySelector(".app-version, .exp-version");
        if (!sizeEl && versionContainer) {
          sizeEl = document.createElement("span");
          sizeEl.className = "f-size";
          versionContainer.appendChild(sizeEl);
        }
        if (!builtEl && versionContainer) {
          builtEl = document.createElement("span");
          builtEl.className = "f-built";
          versionContainer.appendChild(builtEl);
        }

        if (dlBtn) {
          dlBtn.classList.remove("error");
          dlBtn.innerHTML = `
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
              <path d="M12 3v12m0 0 4-4m-4 4-4-4M5 21h14" />
            </svg>
            <span>Download</span>
          `;
          dlBtn.href = asset.browser_download_url;
          if (card.classList.contains("app")) {
            const label = (card.querySelector(".stable-name") || card.querySelector(".app-name")).firstChild.textContent.trim();
            addDownloadOptions(dlBtn, label);
          }
        }

        updateChangelog(card, data.upstream_release || null);
        if (sizeEl) {
          sizeEl.textContent = formatBytes(asset.size);
          sizeEl.classList.remove("skel");
        }
        if (card.classList.contains("exp-item")) {
          const appParent = card.closest(".app");
          const targetDlBtn =
            card.dataset.patchSource === "hush-instagram"
              ? appParent?.querySelector(".dl-hush")
              : appParent?.querySelector(".experimental-dl-btn");
          if (targetDlBtn) {
            targetDlBtn.classList.remove("error");
            targetDlBtn.innerHTML = `
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                <path d="M12 3v12m0 0 4-4m-4 4-4-4M5 21h14" />
              </svg>
              <span>Download</span>
            `;
            targetDlBtn.href = asset.browser_download_url;
            const label = appParent.querySelector(".experimental-name")?.firstChild.textContent.trim();
            addDownloadOptions(targetDlBtn, `${label} · Experimental`);
          }
        }

        const vMatch = asset.name.match(/v?([\d.]+)(?:-[^-]+)?-arm64/i);
        if (vMatch && versionEl) versionEl.textContent = "Ver: " + vMatch[1];

        const builtSource = asset.updated_at || data.published_at;
        if (builtEl && builtSource) {
          builtEl.textContent = "Build time: " + formatBuiltAt(builtSource);
          builtEl.classList.remove("skel");
        }

        card.dataset.releaseTime = data.published_at || data.created_at || "";
      });
    }

    if (rateLimitTriggered) {
      updateRateLimitWarning();
    } else {
      hideTopWarning();
    }
  }

  // Initial render of all release cards
  updateAllReleaseCards(false);

  // --- Downloader (YTindir) Pipeline Setup ---
  async function updateDownloader(manifest) {
    const row =
      document.getElementById("ytindir-row") ||
      document.getElementById("ytdlnis-row");
    if (!row) return;
    const versionEl =
      document.getElementById("ytindir-version") ||
      document.getElementById("ytdlnis-version");
    const linkEl =
      document.getElementById("ytindir-link") ||
      document.getElementById("ytdlnis-link");

    try {
      const m = manifest || (await getLocalManifest());
      const data = m?.ytindir || m?.ytdlnis;
      if (data) {
        const asset =
          (data.assets || []).find(
            (a) =>
              a.name.toLowerCase().endsWith(".apk") &&
              (a.name.toLowerCase().includes("arm64") ||
                a.name.toLowerCase().includes("universal")),
          ) ||
          (data.assets || []).find((a) =>
            a.name.toLowerCase().endsWith(".apk"),
          );
        if (asset && linkEl) linkEl.href = asset.browser_download_url;
        if (data.tag_name && versionEl) {
          versionEl.textContent = ` (${data.tag_name.replace(/^v/, "v")})`;
        }
      }
    } catch (e) {}
  }

  updateDownloader();

  // --- Refresh Button Handler ---
  const refreshBtn = document.getElementById("refresh-releases");
  if (refreshBtn) {
    refreshBtn.addEventListener("click", async () => {
      const svg = refreshBtn.querySelector("svg");
      if (svg) svg.style.animation = "spin 0.8s linear infinite";
      refreshBtn.disabled = true;
      refreshBtn.style.pointerEvents = "none";

      try {
        // Hard-fetch fresh manifest bypassing browser & CDN caches
        const freshManifest = await getLocalManifest(true);

        // Instantly refresh all release cards & download links in DOM
        await updateAllReleaseCards(true);

        // Instantly refresh downloader link
        await updateDownloader(freshManifest);

        // Instantly refresh What's New section
        const freshReleases = freshManifest?.repos?.["mahfujarr/patchpile"];
        if (Array.isArray(freshReleases) && freshReleases.length > 0) {
          setupWhatsNew(freshReleases);
        }

        // Hard refresh CI run status
        await fetchLatestCiRun(true);

        showToast("All release links refreshed to latest!");
      } catch (err) {
        console.error("Failed to refresh release links:", err);
        showToast("Failed to refresh: " + (err.message || "Network error"));
      } finally {
        if (svg) svg.style.animation = "";
        refreshBtn.disabled = false;
        refreshBtn.style.pointerEvents = "";
      }
    });
  }
})();

// --- Add spinner animation CSS ---
if (!document.getElementById("spinner-style")) {
  const style = document.createElement("style");
  style.id = "spinner-style";
  style.textContent = `@keyframes spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }`;
  document.head.appendChild(style);
}

// --- Supabase Visitor Counter ---
(async () => {
  const counterEl = document.getElementById("visit-count");
  if (!counterEl) return;

  const hasVisited = sessionStorage.getItem("patchpile-hit");

  try {
    let count;

    if (hasVisited) {
      const { data, error } = await supabaseClient.rpc("get_views");

      if (error) throw error;

      count = data;
    } else {
      const { data, error } = await supabaseClient.rpc("increment_views");

      if (error) throw error;

      count = data;
      sessionStorage.setItem("patchpile-hit", "true");
    }

    counterEl.textContent = Number(count).toLocaleString();
  } catch (e) {
    console.error("Visitor counter error:", e);
    counterEl.textContent = "Unavailable";
  }
})();

// --- Web Push Notifications Manager ---
(function () {
  const VAPID_PUBLIC_KEY =
    "BKHQ6jfcI8aUOUHR10SH2DmKDTEz9kX9thkdzR-8ZEY462f8LMutAfe9XLcxMnFye4rCS1tZ0i3Gnx1oNy-tjmE";

  function urlBase64ToUint8Array(base64String) {
    const padding = "=".repeat((4 - (base64String.length % 4)) % 4);
    const base64 = (base64String + padding)
      .replace(/-/g, "+")
      .replace(/_/g, "/");
    const rawData = window.atob(base64);
    const outputArray = new Uint8Array(rawData.length);
    for (let i = 0; i < rawData.length; ++i) {
      outputArray[i] = rawData.charCodeAt(i);
    }
    return outputArray;
  }

  const notifToggle = document.getElementById("notif-toggle");

  const isSupported =
    "serviceWorker" in navigator &&
    "PushManager" in window &&
    "Notification" in window;

  function updateUiState(state) {
    if (state === "active") {
      notifToggle?.classList.add("active");
      notifToggle?.classList.remove("denied");
      notifToggle?.setAttribute(
        "title",
        "Release notifications active (click to turn off)",
      );
    } else if (state === "denied") {
      notifToggle?.classList.remove("active");
      notifToggle?.classList.add("denied");
      notifToggle?.setAttribute(
        "title",
        "Notifications blocked in browser settings",
      );
    } else {
      notifToggle?.classList.remove("active", "denied");
      notifToggle?.setAttribute(
        "title",
        "Turn on instant release notifications",
      );
    }
  }

  const SUPABASE_URL = "https://anikploodichlpgfymiq.supabase.co";
  const SUPABASE_KEY = "sb_publishable_r6Q5fgqVFu9TkH21jtmGjw_9MRXOYz8";

  async function syncSubscriptionToSupabase(sub) {
    if (!sub || !sub.endpoint) return;
    const subJson = typeof sub.toJSON === "function" ? sub.toJSON() : sub;
    const payload = {
      endpoint: subJson.endpoint,
      p256dh: subJson.keys?.p256dh || "",
      auth: subJson.keys?.auth || "",
      user_agent: (navigator.userAgent || "").slice(0, 200),
      updated_at: new Date().toISOString(),
    };

    // 1. Try Supabase Client if available
    const client = window.supabaseClient;
    if (client) {
      try {
        const { error } = await client
          .from("push_subscriptions")
          .upsert(payload, { onConflict: "endpoint" });
        if (!error) {
          console.log("[Push] Subscription synced to Supabase successfully.");
          return;
        }
        console.warn("[Push] Supabase SDK upsert error:", error.message);
      } catch (err) {
        console.warn("[Push] Supabase SDK exception:", err);
      }
    }

    // 2. Direct REST API upsert fallback (always works independently)
    try {
      const res = await fetch(
        `${SUPABASE_URL}/rest/v1/push_subscriptions?on_conflict=endpoint`,
        {
          method: "POST",
          headers: {
            apikey: SUPABASE_KEY,
            Authorization: `Bearer ${SUPABASE_KEY}`,
            "Content-Type": "application/json",
            Prefer: "resolution=merge-duplicates",
          },
          body: JSON.stringify(payload),
        },
      );
      if (res.ok) {
        console.log(
          "[Push] Subscription synced via direct REST API successfully.",
        );
      } else {
        const errBody = await res.text();
        console.error(
          "[Push] Direct Supabase REST sync failed:",
          res.status,
          errBody,
        );
      }
    } catch (netErr) {
      console.error("[Push] Network error syncing to Supabase:", netErr);
    }
  }

  async function deleteSubscriptionFromSupabase(endpoint) {
    if (!endpoint) return;
    const client = window.supabaseClient;
    if (client) {
      try {
        await client
          .from("push_subscriptions")
          .delete()
          .eq("endpoint", endpoint);
        return;
      } catch (_) {}
    }
    try {
      await fetch(
        `${SUPABASE_URL}/rest/v1/push_subscriptions?endpoint=eq.${encodeURIComponent(endpoint)}`,
        {
          method: "DELETE",
          headers: {
            apikey: SUPABASE_KEY,
            Authorization: `Bearer ${SUPABASE_KEY}`,
          },
        },
      );
    } catch (_) {}
  }

  // Initial passive status check - NEVER request permission on load
  if (!isSupported) {
    updateUiState("unsupported");
  } else if (Notification.permission === "denied") {
    updateUiState("denied");
  } else if (Notification.permission === "granted") {
    navigator.serviceWorker.getRegistration().then((reg) => {
      if (!reg) {
        updateUiState("inactive");
        return;
      }
      reg.pushManager.getSubscription().then(async (sub) => {
        if (sub) {
          updateUiState("active");
          // Re-sync existing subscription to Supabase so it's guaranteed to be registered!
          await syncSubscriptionToSupabase(sub);
        } else {
          updateUiState("inactive");
        }
      });
    });
  } else {
    // Permission is "default" -> keep idle/inactive. DO NOT prompt.
    updateUiState("inactive");
  }

  async function handleToggleClick() {
    if (!isSupported) {
      if (/iPhone|iPad|iPod/.test(navigator.userAgent)) {
        showToast(
          "On iOS, tap Share → 'Add to Home Screen' first to enable push notifications.",
        );
      } else {
        showToast("Push notifications are not supported in this browser.");
      }
      return;
    }

    if (Notification.permission === "denied") {
      showToast(
        "⚠️ Notifications are blocked. Please allow notifications in site permissions to receive build alerts.",
      );
      updateUiState("denied");
      return;
    }

    // Check if an existing subscription is active
    let reg;
    try {
      reg = await navigator.serviceWorker.getRegistration();
    } catch (e) {
      reg = null;
    }

    let currentSub = null;
    if (reg) {
      try {
        currentSub = await reg.pushManager.getSubscription();
      } catch (e) {
        currentSub = null;
      }
    }

    if (currentSub) {
      // User deliberately clicked to turn notifications OFF
      try {
        const endpoint = currentSub.endpoint;
        await currentSub.unsubscribe();
        localStorage.setItem("patchpile-notif-enabled", "false");
        updateUiState("inactive");
        showToast("🔕 Release notifications turned off.");
        await deleteSubscriptionFromSupabase(endpoint);
      } catch (e) {
        console.error("Error unsubscribing:", e);
        showToast("Could not unsubscribe: " + e.message);
      }
      return;
    }

    // User deliberately clicked to turn notifications ON -> Request permission now!
    try {
      const permission = await Notification.requestPermission();
      if (permission !== "granted") {
        if (permission === "denied") {
          updateUiState("denied");
          showToast(
            "Notifications blocked. You can re-enable them in browser settings.",
          );
        } else {
          updateUiState("inactive");
        }
        return;
      }

      // Permission granted! Register SW if not already registered
      if (!reg) {
        reg = await navigator.serviceWorker.register("./sw.js");
      }
      const readyReg = await navigator.serviceWorker.ready;

      // Clean up any stale subscription before subscribing
      try {
        const existingSub = await readyReg.pushManager.getSubscription();
        if (existingSub) {
          await existingSub.unsubscribe();
        }
      } catch (_) {}

      // Subscribe to Web Push
      const appServerKey = urlBase64ToUint8Array(VAPID_PUBLIC_KEY);
      const newSub = await readyReg.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: appServerKey,
      });

      localStorage.setItem("patchpile-notif-enabled", "true");
      updateUiState("active");
      showToast(
        "🔔 Notifications enabled! You'll be notified instantly when new builds are published.",
      );

      // Instant device confirmation notification
      try {
        await readyReg.showNotification("🔔 Patchpile Notifications Active", {
          body: "Instant alerts are ready! You'll be notified when new APK builds are published.",
          icon: "./assets/favicon.svg",
          badge: "./assets/favicon.svg",
          tag: "patchpile-welcome",
        });
      } catch (e) {}

      // Sync subscription to Supabase
      await syncSubscriptionToSupabase(newSub);
    } catch (err) {
      console.error("Failed to enable push notifications:", err);
      const errStr = String(err?.message || err);

      let isBrave = false;
      try {
        isBrave =
          Boolean(navigator.brave) &&
          typeof navigator.brave.isBrave === "function" &&
          (await navigator.brave.isBrave());
      } catch (_) {}

      if (
        isBrave &&
        (errStr.includes("push service error") ||
          errStr.includes("Registration failed"))
      ) {
        showToast(
          "🦁 Brave blocks push messaging by default. Open brave://settings/privacy, enable 'Use Google services for push messaging', and relaunch Brave.",
          9000,
        );
      } else if (
        errStr.includes("push service error") ||
        errStr.includes("Registration failed")
      ) {
        showToast(
          "⚠️ Push service unreachable. Check if an ad blocker or VPN blocks Google FCM.",
          8000,
        );
      } else {
        showToast("Could not enable notifications: " + errStr);
      }
      updateUiState("inactive");
    }
  }

  if (notifToggle) {
    notifToggle.addEventListener("click", handleToggleClick);
  }
})();
