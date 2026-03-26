async function parseJson(response) {
  if (!response.ok) {
    const text = await response.text();
    throw new Error(text || `请求失败: ${response.status}`);
  }
  return response.json();
}

function splitSseChunks(buffer) {
  const normalized = buffer.replace(/\r\n/g, "\n");
  const parts = normalized.split("\n\n");
  return {
    complete: parts.slice(0, -1),
    rest: parts[parts.length - 1] ?? ""
  };
}

function parseSseEvent(chunk) {
  const payload = chunk
    .split(/\r?\n/)
    .filter((line) => line.trimStart().startsWith("data:"))
    .map((line) => line.trimStart().replace(/^data:\s*/, ""))
    .join("\n")
    .trim();

  if (!payload) return null;
  if (payload === "[DONE]") {
    return { type: "end" };
  }

  try {
    return JSON.parse(payload);
  } catch {
    return null;
  }
}

function handleSseEvent(event, handlers) {
  if (!event) return;

  if (event.type === "reasoning" && handlers.onReasoning) {
    handlers.onReasoning(event.content || "");
  } else if (event.type === "separator" && handlers.onSeparator) {
    handlers.onSeparator();
  } else if (event.type === "content" && handlers.onContent) {
    handlers.onContent(event.content || "");
  } else if (event.type === "end" && handlers.onEnd) {
    handlers.onEnd();
  }
}

export async function streamPlannerChat({ messages, prompt }, handlers = {}) {
  const response = await fetch("/api/chat", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream"
    },
    cache: "no-store",
    body: JSON.stringify({
      prompt,
      messages
    })
  });

  if (!response.ok || !response.body) {
    const text = await response.text();
    throw new Error(text || `聊天请求失败: ${response.status}`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) {
        buffer += decoder.decode();
        break;
      }

      buffer += decoder.decode(value, { stream: true });
      const { complete, rest } = splitSseChunks(buffer);
      buffer = rest;

      complete.forEach((chunk) => {
        handleSseEvent(parseSseEvent(chunk), handlers);
      });
    }
  } finally {
    reader.releaseLock();
  }

  const tailEvent = parseSseEvent(buffer);
  handleSseEvent(tailEvent, handlers);
}

export function extractPreferences(prompt) {
  return fetch("/api/chat", {
    method: "POST",
    headers: {
      "Content-Type": "application/json"
    },
    body: JSON.stringify({
      prompt,
      extract_preferences: true
    })
  }).then(parseJson);
}

export function fetchUnifiedData(preferences) {
  return fetch("/api/unified_data", {
    method: "POST",
    headers: {
      "Content-Type": "application/json"
    },
    body: JSON.stringify(preferences)
  }).then(parseJson);
}

export function fetchPreTripPlan(payload) {
  return fetch("/api/pretrip_plan", {
    method: "POST",
    headers: {
      "Content-Type": "application/json"
    },
    body: JSON.stringify(payload)
  }).then(parseJson);
}

export function fetchRealtimeWeather(lat, lng) {
  return fetch(`/api/weather?location=${encodeURIComponent(`${lat},${lng}`)}&days=1`).then(parseJson);
}

export function fetchRealtimeTripSuggestion(payload, options = {}) {
  return fetch("/api/realtime_trip_suggestion", {
    method: "POST",
    headers: {
      "Content-Type": "application/json"
    },
    body: JSON.stringify(payload),
    signal: options.signal
  }).then(parseJson);
}

export function fetchDestinationCompanion(payload, options = {}) {
  return fetch("/api/destination_companion", {
    method: "POST",
    headers: {
      "Content-Type": "application/json"
    },
    body: JSON.stringify(payload),
    signal: options.signal
  }).then(parseJson);
}

export function fetchTravelNoteDraft(payload) {
  return fetch("/api/travel_note_draft", {
    method: "POST",
    headers: {
      "Content-Type": "application/json"
    },
    body: JSON.stringify(payload)
  }).then(parseJson);
}

export function fetchKnowledgeGraphData() {
  return fetch("/api/graph_data").then(parseJson);
}

export function fetchExplorerGraphData() {
  return fetch("/api/data").then(parseJson);
}
