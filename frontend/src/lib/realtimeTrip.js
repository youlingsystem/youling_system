function toFiniteNumber(value) {
  const numeric = typeof value === "string" ? Number(value.trim()) : Number(value);
  return Number.isFinite(numeric) ? numeric : null;
}

function normalizeVisitMinutes(stop) {
  const explicit = toFiniteNumber(stop?.visit_time ?? stop?.visitTime);
  if (explicit && explicit > 0) {
    return explicit;
  }

  const name = String(stop?.name || "");
  if (name.includes("灵隐")) return 150;
  if (name.includes("西湖") || name.includes("望山桥")) return 105;
  if (name.includes("龙井")) return 120;
  return 90;
}

export function estimateEtaMinutes(distanceMeters) {
  const distance = toFiniteNumber(distanceMeters);
  if (!distance || distance <= 0) {
    return null;
  }

  const walkingMetersPerMinute = 72;
  return Math.max(Math.round(distance / walkingMetersPerMinute), 3);
}

export function formatClockTime(date = new Date()) {
  const formatter = new Intl.DateTimeFormat("zh-CN", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false
  });
  return formatter.format(date);
}

export function buildRealtimeTripContext({
  currentPosition,
  weather,
  currentStop,
  currentStopIndex,
  flattenedStops,
  distanceToNextStopMeters,
  persona,
  now = new Date()
}) {
  const remainingRoute = (flattenedStops || []).slice(currentStopIndex || 0);
  const etaMinutes = estimateEtaMinutes(distanceToNextStopMeters);
  const remainingTimeMinutes =
    remainingRoute.reduce((total, stop) => total + normalizeVisitMinutes(stop), 0) +
    Math.max(remainingRoute.length - 1, 0) * 20;

  const weatherText = weather?.current?.condition?.text || "天气同步中";
  const temperature = Number.isFinite(weather?.current?.temp_c) ? weather.current.temp_c : null;
  const currentPositionLabel =
    currentPosition && Number.isFinite(currentPosition.lat) && Number.isFinite(currentPosition.lng)
      ? `已定位在 ${currentPosition.lat.toFixed(4)}, ${currentPosition.lng.toFixed(4)}`
      : "暂未获取精确定位，按当前路线预估";

  return {
    currentTime: now.toISOString(),
    currentTimeLabel: formatClockTime(now),
    currentWeather: {
      text: weatherText,
      temperature
    },
    currentPosition: currentPosition
      ? {
          lat: currentPosition.lat,
          lng: currentPosition.lng
        }
      : null,
    currentPositionLabel,
    nextStop: currentStop
      ? {
          id: currentStop.id,
          name: currentStop.name,
          description: currentStop.description || currentStop.cultural_description || "",
          dayIndex: currentStop.dayIndex,
          stopIndex: currentStop.stopIndex,
          visitTime: normalizeVisitMinutes(currentStop)
        }
      : null,
    distanceToNextStopMeters: Number.isFinite(distanceToNextStopMeters) ? distanceToNextStopMeters : null,
    etaMinutes,
    remainingRoute: remainingRoute.map((stop) => ({
      id: stop.id,
      name: stop.name,
      dayIndex: stop.dayIndex,
      stopIndex: stop.stopIndex
    })),
    remainingTimeMinutes,
    persona: persona || "guide"
  };
}

export function buildSuggestionContextSummary(context) {
  if (!context?.nextStop) {
    return "路线生成后，这里会按当前时间、天气和下一站动态给建议。";
  }

  const pieces = [`现在 ${context.currentTimeLabel || "当前时段"}`];
  if (context.currentWeather?.text) {
    pieces.push(
      context.currentWeather.temperature != null
        ? `${context.currentWeather.text} ${context.currentWeather.temperature}°C`
        : context.currentWeather.text
    );
  }
  pieces.push(`下一站是 ${context.nextStop.name}`);
  if (context.etaMinutes) {
    pieces.push(`预计约 ${context.etaMinutes} 分钟到达`);
  }
  if (context.remainingRoute?.length > 1) {
    pieces.push(`后面还有 ${context.remainingRoute.length - 1} 站`);
  }
  return pieces.join("，");
}
