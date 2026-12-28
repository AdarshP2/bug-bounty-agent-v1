const form = document.querySelector("#search-form");
const statusMessage = document.querySelector("#status");
const results = document.querySelector("#results");
const sourceFreshness = document.querySelector("#source-freshness");
const tabs = [...document.querySelectorAll(".tab")];
const platformOptions = [...document.querySelectorAll(".platform-option")];
const searchButton = form.querySelector(".search-button");
let activeKind = "opportunities";

const refreshPolicyByKind = {
  opportunities: "Combined public feeds · refreshed daily; India searches use a cached hourly Himalayas refresh.",
  jobs: "Public job feeds · refreshed daily; India searches use a cached hourly Himalayas refresh.",
  bounties: "Public program snapshots · checked when searched and cached briefly to respect source limits.",
  github: "GitHub public issues · checked when searched and cached briefly by the service.",
  opire: "Opire public rewards · checked when searched and cached briefly by the service.",
};

function updateFreshness(kind, items = []) {
  const timestamps = items
    .map((item) => item.fetched_at)
    .filter((value) => typeof value === "string")
    .map((value) => new Date(value))
    .filter((value) => !Number.isNaN(value.getTime()));
  if (!timestamps.length) {
    sourceFreshness.textContent = `Data freshness: ${refreshPolicyByKind[kind]}`;
    return;
  }
  const latest = new Date(Math.max(...timestamps.map((value) => value.getTime())));
  sourceFreshness.textContent = `Latest source data: ${latest.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })} · ${refreshPolicyByKind[kind]}`;
}

const endpointByKind = {
  opportunities: "/api/opportunities",
  jobs: "/api/jobs",
  bounties: "/api/bounties",
  github: "/api/github-issues",
  opire: "/api/opire-rewards",
};

function splitTerms(value) {
  return value.split(",").map((term) => term.trim()).filter(Boolean);
}

function setKind(kind) {
  activeKind = kind;
  for (const tab of tabs) {
    const active = tab.dataset.kind === kind;
    tab.classList.toggle("active", active);
    tab.setAttribute("aria-selected", String(active));
  }
  for (const fieldGroup of document.querySelectorAll("[id^='fields-']")) {
    fieldGroup.classList.toggle("hidden", fieldGroup.id !== `fields-${kind}`);
  }
  results.replaceChildren();
  statusMessage.classList.remove("error");
  statusMessage.textContent = "Choose a search type and add any preferences to get started.";
  updateFreshness(kind);
}

function addText(parent, tagName, className, value) {
  const element = document.createElement(tagName);
  if (className) element.className = className;
  element.textContent = value ?? "";
  parent.append(element);
  return element;
}

function safeLink(value) {
  if (typeof value !== "string") return null;
  try {
    const url = new URL(value);
    return url.protocol === "https:" && !url.username && !url.password ? url.href : null;
  } catch {
    return null;
  }
}

function retrievedLabel(value) {
  if (typeof value !== "string" || !value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return `Retrieved ${date.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}`;
}

function resultDetails(kind, item) {
  if (kind === "opportunities") {
    return {
      title: item.title,
      subtitle: [item.organization, item.category, item.job_type, item.location].filter(Boolean).join(" · "),
      url: item.url,
      score: `Fit ${item.fit_score}/100 · Trust ${item.trust_score}/100`,
      tags: [...(item.matched_skills ?? []), ...(item.evidence ?? [])],
      review: item.review_notes ?? [],
    };
  }
  if (kind === "jobs") {
    return {
      title: item.title,
      subtitle: [item.company, item.category, item.job_type].filter(Boolean).join(" · "),
      url: item.url,
      score: `Fit ${item.fit_score}/100`,
      tags: [...(item.matched_skills ?? []), ...(item.evidence ?? [])],
      review: (item.review_notes ?? []).slice(0, 3),
    };
  }
  if (kind === "bounties") {
    const reward = item.max_reward
      ? `Max ${item.max_reward.value} ${item.max_reward.currency ?? ""}`.trim()
      : "Reward not stated";
    return {
      title: item.name,
      subtitle: [item.platform, item.status, reward].filter(Boolean).join(" · "),
      url: item.url,
      score: item.offers_bounties ? "Bounty evidence" : "Review",
      tags: item.bounty_evidence ?? [],
      review: item.review_notes ?? [],
    };
  }
  if (kind === "github") {
    return {
      title: item.title,
      subtitle: [item.repository, `Issue #${item.number}`].filter(Boolean).join(" · "),
      url: item.url,
      score: `Priority ${item.priority_score}`,
      tags: item.matched_skills ?? [],
      review: item.review_notes ?? [],
    };
  }
  const reward = item.reported_reward
    ? `Reported ${item.reported_reward.value} ${item.reported_reward.currency ?? ""}`.trim()
    : "Reported reward unknown";
  return {
    title: item.title,
    subtitle: [item.project, reward, ...(item.languages ?? [])].filter(Boolean).join(" · "),
    url: item.url,
    score: "Verify listing",
    tags: [],
    review: item.review_notes ?? [],
  };
}

function renderResults(kind, items) {
  results.replaceChildren();
  updateFreshness(kind, items);
  for (const item of items) {
    const details = resultDetails(kind, item);
    const card = document.createElement("article");
    card.className = "result-card";
    const top = document.createElement("div");
    top.className = "result-top";
    const heading = document.createElement("div");
    const title = addText(heading, "h3", "result-title", "");
    const href = safeLink(details.url);
    if (href) {
      const link = document.createElement("a");
      link.href = href;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.textContent = details.title || "Untitled opportunity";
      title.append(link);
    } else {
      title.textContent = details.title || "Untitled opportunity";
    }
    addText(heading, "p", "result-meta", details.subtitle);
    top.append(heading);
    addText(top, "span", "score", details.score);
    card.append(top);
    if (details.tags.length) {
      const tags = document.createElement("div");
      tags.className = "result-notes";
      for (const tag of details.tags.slice(0, 6)) addText(tags, "span", "tag", tag);
      card.append(tags);
    }
    if (details.review.length) {
      addText(card, "p", "review", details.review.slice(0, 3).join(" "));
    }
    const retrieved = retrievedLabel(item.fetched_at);
    if (retrieved) addText(card, "p", "result-freshness", retrieved);
    results.append(card);
  }
}

function requestBody() {
  const fieldValue = (name) =>
    document.querySelector(`#fields-${activeKind} [name="${name}"]`)?.value ?? "";
  const limit = Number(form.querySelector('[name="limit"]').value);
  if (activeKind === "opportunities" || activeKind === "jobs") {
    return {
      skills: splitTerms(fieldValue("skills")),
      sectors: splitTerms(fieldValue("sectors")),
      locations: splitTerms(fieldValue("locations")),
      job_types: splitTerms(fieldValue("job_types")),
      limit,
    };
  }
  if (activeKind === "bounties") {
    const platforms = platformOptions
      .filter((option) => option.classList.contains("selected"))
      .map((option) => option.dataset.platform);
    return { platforms, limit };
  }
  if (activeKind === "github") {
    const repository = fieldValue("repository").trim();
    return {
      skills: splitTerms(fieldValue("skills")),
      ...(repository ? { repository } : {}),
      limit,
    };
  }
  const language = fieldValue("language").trim();
  return { ...(language ? { language } : {}), limit };
}

for (const tab of tabs) tab.addEventListener("click", () => setKind(tab.dataset.kind));
for (const option of platformOptions) {
  option.addEventListener("click", () => {
    const selected = option.classList.toggle("selected");
    option.setAttribute("aria-pressed", String(selected));
  });
}

updateFreshness(activeKind);

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  searchButton.disabled = true;
  results.replaceChildren();
  statusMessage.classList.remove("error");
  statusMessage.textContent = "Searching public listings · your preferences are used only for this search.";
  try {
    const response = await fetch(endpointByKind[activeKind], {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(requestBody()),
      credentials: "same-origin",
      redirect: "error",
    });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error || "Search failed. Please try again.");
    renderResults(activeKind, payload.results ?? []);
    statusMessage.textContent = payload.results?.length
      ? `${payload.results.length} result${payload.results.length === 1 ? "" : "s"} found. Verify details on the original listing.`
      : "No results found. Try broader preferences or another search type.";
  } catch (error) {
    statusMessage.classList.add("error");
    statusMessage.textContent = error instanceof Error ? error.message : "Search failed. Please try again.";
  } finally {
    searchButton.disabled = false;
  }
});
