(() => {
  "use strict";

  const byId = id => document.getElementById(id);
  const form = byId("search");
  const input = byId("term");
  const card = byId("result");
  const heading = byId("heading");
  const message = byId("message");
  const inputError = byId("search-error");
  const announcement = byId("search-announcement");
  const notice = byId("notice");
  const list = byId("passages");
  const template = byId("passage-template");
  const more = byId("more");
  const viewer = byId("viewer");
  const viewerScroll = byId("viewer-scroll");
  const viewerPage = byId("viewer-page");
  const viewerStatus = byId("viewer-status");
  const previousPage = byId("previous-page");
  const nextPage = byId("next-page");

  let results = [];
  let displayed = 0;
  let searchRequest;
  let pageRequest;
  let selected;
  let pageNumber;
  let opener;
  let listPosition;

  async function request(url, signal) {
    const response = await fetch(url, { credentials: "same-origin", signal });
    signal.throwIfAborted();
    if (response.status === 401) {
      // The homepage search resumes in the library after sign-in.
      const next = (form.getAttribute("action") || location.pathname) + location.search;
      location.replace("/infobyte-auth/login.html?next=" + encodeURIComponent(next));
      throw new Error("Аккаунтқа кіру қажет.");
    }
    if (!response.ok) {
      const body = await response.json().catch(() => null);
      const detail = typeof body?.detail === "string" ? body.detail : "";
      throw new Error(detail || "Сервер сұранысты орындай алмады (" + response.status + ").");
    }
    return response;
  }

  function status(title, detail, problem = false) {
    card.classList.toggle("is-problem", problem);
    heading.textContent = title;
    message.textContent = detail;
    message.hidden = !detail;
    if (announcement) announcement.textContent = [title, detail].filter(Boolean).join(" ");
  }

  function clearInputError() {
    input.removeAttribute("aria-invalid");
    if (inputError) {
      inputError.hidden = true;
      inputError.textContent = "";
    }
  }

  function showInputError(title, detail) {
    input.setAttribute("aria-invalid", "true");
    if (inputError) {
      card.hidden = true;
      inputError.textContent = detail;
      inputError.hidden = false;
      if (announcement) announcement.textContent = detail;
    } else {
      status(title, detail, true);
    }
    input.focus();
  }

  function appendResults() {
    const batch = results.slice(displayed, displayed + 20);
    const fragment = document.createDocumentFragment();
    for (const item of batch) {
      const article = template.content.firstElementChild.cloneNode(true);
      article.querySelector(".book").textContent = item.book;
      article.querySelector(".page-number").textContent = item.page;
      const mark = document.createElement("mark");
      mark.textContent = item.match;
      article.querySelector(".excerpt").append(item.before, mark, item.after);
      const button = article.querySelector("button");
      button.setAttribute("aria-label", button.textContent.trim() + ": «" + item.book + "», " + item.page + "-бет");
      button.addEventListener("click", () => openViewer(item, button));
      fragment.append(article);
    }
    list.append(fragment);
    displayed += batch.length;
    more.hidden = displayed === results.length;
  }

  async function search() {
    searchRequest?.abort();
    const task = new AbortController();
    searchRequest = task;
    const term = input.value.trim().replace(/\s+/gu, " ");
    const url = new URL(location.href);
    if (term) url.searchParams.set("q", term);
    else url.searchParams.delete("q");
    history.replaceState(null, "", url);

    list.replaceChildren();
    results = [];
    displayed = 0;
    more.hidden = true;
    notice.hidden = true;
    notice.textContent = "";
    card.hidden = false;
    card.setAttribute("aria-busy", "false");
    clearInputError();
    if (!term) {
      showInputError("Қай терминді іздейсіз?", "Сөзді не тақырыпты жазыңыз немесе іздеу мысалдарының бірін таңдаңыз.");
      return;
    }
    if (term.length > input.maxLength) {
      showInputError("Термин тым ұзын", "Іздеу сұранысы " + input.maxLength + " таңбадан аспауы керек.");
      return;
    }
    card.setAttribute("aria-busy", "true");
    status("Ізделуде…", "«" + term + "» термині кітаптардан ізделуде.");
    try {
      const response = await request("/api/books/search?" + new URLSearchParams({ q: term }), task.signal);
      const data = await response.json().catch(() => null);
      if (task.signal.aborted) return;
      if (!Array.isArray(data?.results) || typeof data.notice !== "string") {
        throw new Error("Сервердің іздеу жауабын оқу мүмкін болмады.");
      }
      results = data.results;
      if (results.length) {
        status("Табылған сөйлемдер (" + results.length + ")", "");
        notice.textContent = data.notice;
        notice.hidden = !data.notice;
        appendResults();
      } else if (data.notice) {
        status("Іздеу толық орындалмады", data.notice, true);
      } else {
        status("Термин табылмады", "«" + term + "» бойынша нәтиже жоқ. Басқа сөзді немесе қысқалау тіркесті қолданып көріңіз.");
      }
    } catch (error) {
      if (!task.signal.aborted) {
        const detail = error instanceof TypeError ? "Серверге қосылу мүмкін болмады." : error.message;
        status("Іздеу орындалмады", detail, true);
      }
    } finally {
      if (!task.signal.aborted) card.setAttribute("aria-busy", "false");
    }
  }

  function openViewer(item, button) {
    selected = item;
    opener = button;
    listPosition = { left: window.scrollX, top: window.scrollY };
    byId("viewer-title").textContent = item.book;
    byId("viewer-sentence").textContent = item.before + item.match + item.after;
    viewer.showModal();
    loadPage(item.page);
  }

  function highlight([left, top, right, bottom]) {
    const marker = document.createElement("span");
    marker.className = "pdf-highlight";
    marker.style.left = left * 100 + "%";
    marker.style.top = top * 100 + "%";
    marker.style.width = (right - left) * 100 + "%";
    marker.style.height = (bottom - top) * 100 + "%";
    marker.setAttribute("aria-hidden", "true");
    return marker;
  }

  async function loadPage(number) {
    pageRequest?.abort();
    const task = new AbortController();
    pageRequest = task;
    pageNumber = number;
    byId("viewer-position").textContent = "PDF беті: " + number + " / " + selected.page_count;
    previousPage.disabled = number <= 1;
    nextPage.disabled = number >= selected.page_count;
    viewerPage.replaceChildren();
    viewerPage.hidden = true;
    viewerStatus.textContent = "PDF беті жүктелуде…";
    viewerStatus.hidden = false;
    let source;
    try {
      const url = "/api/books/" + encodeURIComponent(selected.book_id) + "/pages/" + number +
        "?" + new URLSearchParams({ version: selected.version });
      const response = await request(url, task.signal);
      source = URL.createObjectURL(await response.blob());
      const image = new Image();
      image.alt = selected.book + ", PDF " + number + "-бет";
      image.src = source;
      await image.decode().catch(() => { throw new Error("PDF бетінің кескінін оқу мүмкін болмады."); });
      if (task.signal.aborted) return;
      const markers = number === selected.page ? selected.rects.map(highlight) : [];
      viewerPage.replaceChildren(image, ...markers);
      viewerPage.hidden = false;
      viewerStatus.hidden = true;
      if (markers.length) {
        // Both the image and marker use the same page-relative coordinates at every screen size.
        const bounds = viewerScroll.getBoundingClientRect();
        const target = markers[0].getBoundingClientRect();
        viewerScroll.scrollBy({
          left: target.left + target.width / 2 - bounds.left - viewerScroll.clientWidth / 2,
          top: target.top + target.height / 2 - bounds.top - viewerScroll.clientHeight / 2
        });
      } else {
        viewerScroll.scrollTo(0, 0);
      }
    } catch (error) {
      if (!task.signal.aborted) viewerStatus.textContent = "PDF бетін ашу мүмкін болмады. " +
        (error instanceof TypeError ? "Сервермен байланысты тексеріңіз." : error.message);
    } finally {
      if (source) URL.revokeObjectURL(source);
    }
  }

  function closeViewer() {
    pageRequest?.abort();
    viewer.close();
    viewerPage.replaceChildren();
    opener?.focus({ preventScroll: true });
    if (listPosition) window.scrollTo(listPosition);
  }
  viewer.addEventListener("cancel", event => {
    event.preventDefault();
    closeViewer();
  });
  byId("close-viewer").addEventListener("click", closeViewer);
  previousPage.addEventListener("click", () => loadPage(pageNumber - 1));
  nextPage.addEventListener("click", () => loadPage(pageNumber + 1));
  more.addEventListener("click", appendResults);
  form.addEventListener("submit", event => {
    event.preventDefault();
    search();
  });
  input.addEventListener("input", clearInputError);
  for (const chip of document.querySelectorAll("[data-term]")) {
    chip.addEventListener("click", () => {
      input.value = chip.dataset.term;
      form.requestSubmit();
    });
  }
  const initial = new URLSearchParams(location.search).get("q");
  if (initial?.trim()) {
    input.value = initial;
    form.requestSubmit();
  }
})();
