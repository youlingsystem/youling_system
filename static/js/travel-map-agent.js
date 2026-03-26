(function () {
    const DEFAULT_CENTER = [30.2741, 120.1551];
    const DEFAULT_ZOOM = 12;
    const SATELLITE_TILE_URL = "https://webst01.is.autonavi.com/appmaptile?style=6&x={x}&y={y}&z={z}";
    const VECTOR_TILE_URL = "https://webrd01.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={x}&y={y}&z={z}";

    const VOICE_PACKS = {
        guide: { label: "专业导游型", rate: 0.96, pitch: 1.02, persona: "专业导游型" },
        buddy: { label: "幽默搭子型", rate: 1.04, pitch: 1.12, persona: "幽默搭子型" },
        historian: { label: "历史学者型", rate: 0.9, pitch: 0.9, persona: "历史学者型" }
    };

    const DESTINATION_KNOWLEDGE = [
        {
            keys: ["西湖", "west lake"],
            dwell: "预计游览 2 小时",
            route: [
                { title: "湖滨步道开场", desc: "从湖滨或断桥附近进入，用 15 分钟建立整体方位感，先看湖面和远山关系。" },
                { title: "白堤轻步行", desc: "沿白堤慢走到孤山方向，优先保留临水视角和林荫段，适合轻强度慢游。" },
                { title: "曲院风荷延展", desc: "如果时间充足，可以延伸到曲院风荷或苏堤，形成环湖的微循环路线。" }
            ],
            foods: [
                { name: "楼外楼", rating: "4.6", desc: "西湖醋鱼与龙井虾仁稳定，适合作为经典杭帮菜体验。", image: "湖景餐桌" },
                { name: "知味观味庄", rating: "4.5", desc: "片儿川、小笼和杭式点心都比较友好，适合中段补给。", image: "杭帮点心" },
                { name: "湖畔茶食空间", rating: "4.7", desc: "适合休息和轻食下午茶，停留压力小。", image: "茶食休憩" }
            ],
            photos: [
                { name: "断桥东侧长焦位", desc: "适合拍桥面和湖水层次，阴天也容易出片。", image: "桥面长焦" },
                { name: "白堤树荫侧逆光位", desc: "下午四点后光线柔和，适合人物和氛围感照片。", image: "林荫人像" },
                { name: "湖滨夜色边缘位", desc: "蓝调时刻拍城市和湖面反光，适合收尾。", image: "湖滨夜景" }
            ],
            narration: "西湖最迷人的地方，不在于某一个单点景观，而在于山、湖、堤、桥和城市生活如何一起构成杭州的日常审美。沿着湖岸慢慢走，你会发现视线总在被重新组织，这也是西湖游览最值得细品的地方。"
        },
        {
            keys: ["灵隐寺", "灵隐", "lingyin"],
            dwell: "预计游览 2 至 3 小时",
            route: [
                { title: "飞来峰外缘热身", desc: "先在飞来峰石刻区域适应节奏，理解寺院与山体之间的关系。" },
                { title: "主轴礼佛线", desc: "从天王殿到大雄宝殿沿中轴缓慢推进，避免匆忙穿越。" },
                { title: "侧院与回望视角", desc: "在主殿后和侧院停留，适合做更安静的观察和拍照。 " }
            ],
            foods: [
                { name: "寺院素面", rating: "4.7", desc: "清淡但恢复体力快，适合逛完主轴后补给。", image: "寺院素面" },
                { name: "灵隐茶舍", rating: "4.6", desc: "适合雨天或高强度行程中的静态休息。", image: "山门茶席" },
                { name: "法云安缦周边茶点", rating: "4.8", desc: "预算更高，但环境和静谧感都很好。", image: "山林茶点" }
            ],
            photos: [
                { name: "飞来峰石刻取景位", desc: "适合把石刻和山体纹理一起收入画面。", image: "石刻纹理" },
                { name: "山门前纵深位", desc: "拍建筑轴线和行人关系，画面更有层次。", image: "山门纵深" },
                { name: "殿前侧逆光位", desc: "适合氛围感人物照，避免站在主通道正中。", image: "殿前逆光" }
            ],
            narration: "灵隐寺之所以让人印象深刻，不只是因为香火旺，而是它把山林、石刻和礼佛空间自然地缝合在一起。你会感觉自己不是进入一个孤立的建筑，而是在进入一整片被时间浸透的场域。"
        },
        {
            keys: ["法喜寺", "法喜", "faxi"],
            dwell: "预计游览 1.5 至 2 小时",
            route: [
                { title: "入寺缓坡段", desc: "先顺着坡道慢慢进入，不急着拍照，保留第一眼的空间感。" },
                { title: "黄墙回廊与主殿", desc: "黄墙和回廊是氛围核心，建议一边走一边观察光影变化。" },
                { title: "观景收尾", desc: "离开前找高一点的视角回看寺院和山林，适合作为收尾镜头。" }
            ],
            foods: [
                { name: "寺前茶寮", rating: "4.6", desc: "适合停下来喝茶、整理照片和节奏。", image: "回廊茶寮" },
                { name: "素斋小馆", rating: "4.5", desc: "口味清爽，适合和寺院氛围连贯体验。", image: "素斋简餐" },
                { name: "山路咖啡角", rating: "4.4", desc: "适合年轻用户补能量，顺便等天气变化。", image: "山路咖啡" }
            ],
            photos: [
                { name: "黄墙拐角位", desc: "最容易出片的打卡点之一，适合半身和侧身构图。", image: "黄墙肖像" },
                { name: "回廊纵线位", desc: "利用透视关系做氛围感大片。", image: "回廊透视" },
                { name: "高处俯视位", desc: "适合把寺院与远处山景放在同一画面里。", image: "山寺俯视" }
            ],
            narration: "法喜寺很适合慢慢感受。它的魅力不是宏大，而是一种柔和、安静、适合停顿的气质。黄墙、回廊和山林之间的过渡非常自然，所以很多人会在这里获得一种比景点打卡更柔软的体验。"
        },
        {
            keys: ["龙井", "龙井村", "longjing"],
            dwell: "预计游览 2 小时",
            route: [
                { title: "茶园边缘进入", desc: "先从茶园外围看地形和层次，再慢慢进入村落与茶席空间。" },
                { title: "茶体验与讲解", desc: "保留一段完整时间给制茶、品茶或手冲体验。" },
                { title: "村口景观收尾", desc: "离开前在高一点的位置看一次茶园连绵的整体景观。" }
            ],
            foods: [
                { name: "农家茶宴", rating: "4.6", desc: "适合中午顺路解决正餐，也能延续茶文化主题。", image: "茶宴长桌" },
                { name: "手工茶点铺", rating: "4.5", desc: "适合带走伴手礼或轻量补给。", image: "茶点礼盒" },
                { name: "山景咖啡馆", rating: "4.7", desc: "如果想切换年轻化一点的节奏，可以在这里休息。", image: "山景咖啡" }
            ],
            photos: [
                { name: "茶垄曲线位", desc: "适合拍广角景观和人物在茶垄间的动线。", image: "茶垄广角" },
                { name: "村口高坡位", desc: "适合拍层层展开的茶园肌理。", image: "高坡俯拍" },
                { name: "茶桌静物位", desc: "适合拍器物、茶汤和手部细节。", image: "茶桌静物" }
            ],
            narration: "龙井一带的魅力，在于它既是风景，也是生产现场。你一边看到的是茶园的秩序，一边感受到的是茶叶如何进入日常生活，这种从地景到文化再到味觉的完整链条，非常适合作为杭州旅行里的深度体验。"
        }
    ];

    function normalizeText(value) {
        return String(value || "").trim().toLowerCase();
    }

    function getDestinationKnowledge(stopName) {
        const normalized = normalizeText(stopName);
        const matched = DESTINATION_KNOWLEDGE.find((item) =>
            item.keys.some((key) => normalized.includes(normalizeText(key)))
        );

        if (matched) {
            return matched;
        }

        return {
            keys: [normalized],
            dwell: "预计游览 1.5 小时",
            route: [
                { title: "入口建立方向感", desc: "先用几分钟判断入口、主视角和主要动线，再开始深入游览。" },
                { title: "主体验区停留", desc: "优先把最有代表性的景观或文化场景看完整，不要一开始就分散。" },
                { title: "收尾与补给", desc: "留一点时间给休息、拍照和决定要不要继续下一站。" }
            ],
            foods: [
                { name: "附近口碑餐馆", rating: "4.5", desc: "可以根据当下时间选择轻食、咖啡或正餐。", image: "餐饮占位图" },
                { name: "本地风味补给点", rating: "4.4", desc: "适合作为短暂停留和补能量的选择。", image: "风味占位图" }
            ],
            photos: [
                { name: "主景正面位", desc: "适合先拍一张完整景观，建立打卡记录。", image: "景观占位图" },
                { name: "细节氛围位", desc: "再补一组局部纹理、人物或器物细节。", image: "细节占位图" }
            ],
            narration: `${stopName} 这类目的地的最佳打开方式，是先用几分钟建立空间感，再把停留节奏分配给真正值得看的核心点位。相比匆忙打卡，更推荐你把注意力放在它的环境、动线和文化细节上。`
        };
    }

    function flattenRoutes(routes) {
        const flattened = [];
        (routes || []).forEach((dayRoute, dayIndex) => {
            (dayRoute || []).forEach((poi, stopIndex) => {
                const latitude = Number(poi.latitude);
                const longitude = Number(poi.longitude);
                if (!Number.isFinite(latitude) || !Number.isFinite(longitude)) {
                    return;
                }

                flattened.push({
                    id: poi.id || `${dayIndex}-${stopIndex}`,
                    name: poi.name || `景点${stopIndex + 1}`,
                    description: poi.description || poi.cultural_description || "",
                    dayIndex,
                    stopIndex,
                    latitude,
                    longitude
                });
            });
        });
        return flattened;
    }

    function createMarkerHtml(index, phase) {
        return `
            <div class="travel-stop-marker ${phase}">
                <span>${index + 1}</span>
            </div>
        `;
    }

    function createTravelMapAgent(options) {
        const settings = options || {};
        const refs = {
            container: settings.container,
            canvas: document.getElementById("travelMapCanvas"),
            locateButton: document.getElementById("travelMapLocateButton"),
            modeButtons: Array.from(document.querySelectorAll(".travel-map-mode")),
            timelineCard: document.getElementById("travelMapTimeline"),
            timelineTitle: document.getElementById("travelMapTimelineTitle"),
            timelineList: document.getElementById("travelMapTimelineList"),
            timelineToggle: document.getElementById("travelMapTimelineToggle"),
            toast: document.getElementById("travelMapToast"),
            suggestionInput: document.getElementById("travelAgentQuestionInput"),
            suggestionSend: document.getElementById("travelAgentQuestionSend"),
            suggestionVoice: document.getElementById("travelAgentVoiceButton"),
            companionBubble: document.getElementById("travelCompanionBubble"),
            destinationPanel: document.getElementById("destinationPanel"),
            destinationClose: document.getElementById("destinationPanelClose"),
            destinationTitle: document.getElementById("destinationTitle"),
            destinationSubtitle: document.getElementById("destinationSubtitle"),
            destinationWeather: document.getElementById("destinationWeather"),
            destinationWeatherTip: document.getElementById("destinationWeatherTip"),
            destinationSource: document.getElementById("destinationCompanionSource"),
            destinationTabs: Array.from(document.querySelectorAll(".destination-tab")),
            routePanel: document.getElementById("destinationTabRoute"),
            foodPanel: document.getElementById("destinationTabFood"),
            photoPanel: document.getElementById("destinationTabPhoto"),
            thread: document.getElementById("destinationAgentThread"),
            destinationInput: document.getElementById("destinationAgentQuestionInput"),
            destinationSend: document.getElementById("destinationAgentQuestionSend"),
            voicePack: document.getElementById("destinationVoicePack"),
            narrationToggle: document.getElementById("destinationNarrationToggle"),
            narrationText: document.getElementById("destinationNarrationText")
        };

        const state = {
            ready: false,
            map: null,
            baseMode: "satellite",
            routeStops: [],
            currentStopIndex: 0,
            currentPosition: null,
            stopLayer: null,
            lineLayer: null,
            userLayer: null,
            activeDestination: null,
            activeTab: "route",
            voicesReady: false,
            locating: false,
            timelineCollapsed: false,
            toastTimer: null,
            locateIntentTimer: null,
            destinationRequestId: 0,
            destinationContextSummary: "",
            latestWeather: null,
            latestWeatherKey: "",
            activeRouteStop: null,
            localWatchId: null
        };

        function getVoicePackMeta(value) {
            return VOICE_PACKS[value] || VOICE_PACKS.guide;
        }

        function getWeatherIconClass(condition) {
            const text = String(condition || "");
            if (text.includes("雨")) return "bi-cloud-rain";
            if (text.includes("雪")) return "bi-cloud-snow";
            if (text.includes("晴")) return "bi-sun";
            if (text.includes("多云")) return "bi-cloud-sun";
            if (text.includes("雾") || text.includes("霾")) return "bi-cloud-fog";
            return "bi-cloud";
        }

        function getWeatherTip(weatherData) {
            const current = weatherData && weatherData.current;
            const condition = current?.condition?.text || "";
            const temp = Number(current?.temp_c);

            if (condition.includes("雨")) {
                return "有降雨可能，建议准备雨具或优先安排室内补给点。";
            }
            if (condition.includes("晴") && Number.isFinite(temp) && temp >= 30) {
                return "日照偏强，建议把暴晒路段控制在午前或傍晚。";
            }
            if (condition.includes("雾") || condition.includes("霾")) {
                return "能见度一般，拍照和远景观赏建议多留调整时间。";
            }
            if (Number.isFinite(temp) && temp <= 8) {
                return "气温偏低，建议注意保暖和步行节奏。";
            }
            return "当前天气适合按计划游览，可继续保持正常节奏。";
        }

        function formatWeatherChip(weatherData) {
            const current = weatherData && weatherData.current;
            if (!current) {
                return {
                    chip: "定位后同步天气",
                    tip: "获取到当前位置后，会自动刷新实时天气与游玩建议。"
                };
            }

            const condition = current.condition?.text || "未知天气";
            const temperature = Number.isFinite(current.temp_c) ? `${current.temp_c}°C` : "";
            const iconClass = getWeatherIconClass(condition);

            return {
                chip: `<i class="bi ${iconClass}"></i> ${condition}${temperature ? ` · ${temperature}` : ""}`,
                tip: getWeatherTip(weatherData)
            };
        }

        async function fetchRealtimeWeather(lat, lng) {
            if (!Number.isFinite(lat) || !Number.isFinite(lng)) {
                return null;
            }

            const roundedKey = `${lat.toFixed(2)},${lng.toFixed(2)}`;
            if (state.latestWeather && state.latestWeatherKey === roundedKey) {
                return state.latestWeather;
            }

            const response = await fetch(`/api/weather?location=${encodeURIComponent(`${lat},${lng}`)}&days=1`);
            if (!response.ok) {
                throw new Error("天气接口请求失败");
            }

            const weatherData = await response.json();
            state.latestWeather = weatherData;
            state.latestWeatherKey = roundedKey;
            window.lastWeatherData = weatherData;
            return weatherData;
        }

        function applyWeatherToPanel(weatherData) {
            const weatherView = formatWeatherChip(weatherData);

            if (refs.destinationWeather) {
                refs.destinationWeather.innerHTML = weatherView.chip;
            }

            if (refs.destinationWeatherTip) {
                refs.destinationWeatherTip.textContent = weatherView.tip;
            }
        }

        function applyWeatherToSuggestion(weatherData) {
            const weatherView = formatWeatherChip(weatherData);
            const currentText = weatherView.chip.replace(/<[^>]+>/g, "").trim();

            if (refs.destinationWeather) {
                refs.destinationWeather.innerHTML = weatherView.chip;
            }

            const suggestionWeather = document.getElementById("travelAgentWeather");
            if (suggestionWeather) {
                suggestionWeather.innerHTML = weatherView.chip;
            }

            if (typeof settings.onWeatherResolved === "function") {
                settings.onWeatherResolved(weatherData, currentText);
            }
        }

        async function syncRealtimeWeather(position, options) {
            const config = options || {};
            const coordinates = position && Number.isFinite(position.latitude) && Number.isFinite(position.longitude)
                ? position
                : state.activeRouteStop;

            if (!coordinates) {
                return null;
            }

            try {
                const weatherData = await fetchRealtimeWeather(coordinates.latitude, coordinates.longitude);
                if (config.applyToSuggestion !== false) {
                    applyWeatherToSuggestion(weatherData);
                }
                if (config.applyToPanel !== false) {
                    applyWeatherToPanel(weatherData);
                }
                return weatherData;
            } catch (error) {
                if (config.toastOnError) {
                    showToast("实时天气获取失败，已保留当前路线视图", { tone: "error", duration: 2600 });
                }
                return null;
            }
        }

        function setBaseMode(mode) {
            if (!state.map) {
                return;
            }

            if (state.vectorLayer) {
                state.map.removeLayer(state.vectorLayer);
            }
            if (state.satelliteLayer) {
                state.map.removeLayer(state.satelliteLayer);
            }

            state.baseMode = mode === "vector" ? "vector" : "satellite";
            const targetLayer = state.baseMode === "vector" ? state.vectorLayer : state.satelliteLayer;
            if (targetLayer) {
                targetLayer.addTo(state.map);
            }

            refs.modeButtons.forEach((button) => {
                button.classList.toggle("is-active", button.dataset.mapMode === state.baseMode);
            });
        }

        function initMap() {
            if (!refs.canvas || !window.L) {
                return;
            }

            state.map = L.map(refs.canvas, {
                zoomControl: false,
                attributionControl: true,
                preferCanvas: true
            });

            state.vectorLayer = L.tileLayer(VECTOR_TILE_URL, {
                maxZoom: 18,
                attribution: "&copy; 高德地图"
            });

            state.satelliteLayer = L.tileLayer(SATELLITE_TILE_URL, {
                maxZoom: 18,
                attribution: "&copy; 高德卫星图"
            });

            setBaseMode(state.baseMode);
            state.map.setView(DEFAULT_CENTER, DEFAULT_ZOOM);
            L.control.zoom({ position: "bottomright" }).addTo(state.map);

            state.stopLayer = L.layerGroup().addTo(state.map);
            state.lineLayer = L.layerGroup().addTo(state.map);
            state.userLayer = L.layerGroup().addTo(state.map);

            window.setTimeout(() => {
                state.map.invalidateSize();
            }, 80);
        }

        function getPhase(index) {
            if (index < state.currentStopIndex) {
                return "visited";
            }
            if (index === state.currentStopIndex) {
                return "active";
            }
            return "upcoming";
        }

        function setTimelineCollapsed(nextValue) {
            state.timelineCollapsed = !!nextValue;
            if (refs.timelineCard) {
                refs.timelineCard.classList.toggle("is-collapsed", state.timelineCollapsed);
            }
            if (refs.timelineToggle) {
                refs.timelineToggle.setAttribute("aria-expanded", String(!state.timelineCollapsed));
                refs.timelineToggle.setAttribute("aria-label", state.timelineCollapsed ? "展开路线时间轴" : "收起路线时间轴");
            }
        }

        function showToast(message, options) {
            if (!refs.toast) {
                return;
            }

            const config = options || {};
            if (state.toastTimer) {
                window.clearTimeout(state.toastTimer);
                state.toastTimer = null;
            }

            refs.toast.textContent = message;
            refs.toast.classList.remove("is-hidden", "is-error", "is-success");

            if (config.tone === "error") {
                refs.toast.classList.add("is-error");
            } else if (config.tone === "success") {
                refs.toast.classList.add("is-success");
            }

            if (!config.persistent) {
                state.toastTimer = window.setTimeout(() => {
                    hideToast();
                }, config.duration || 2600);
            }
        }

        function hideToast() {
            if (!refs.toast) {
                return;
            }

            if (state.toastTimer) {
                window.clearTimeout(state.toastTimer);
                state.toastTimer = null;
            }

            refs.toast.classList.add("is-hidden");
            refs.toast.classList.remove("is-error", "is-success");
        }

        async function queryLocationPermissionState() {
            if (!navigator.permissions || !navigator.permissions.query) {
                return "unsupported";
            }

            try {
                const status = await navigator.permissions.query({ name: "geolocation" });
                return status.state || "prompt";
            } catch (error) {
                return "unsupported";
            }
        }

        function setLocateLoading(isLoading) {
            state.locating = !!isLoading;
            if (!state.locating && state.locateIntentTimer) {
                window.clearTimeout(state.locateIntentTimer);
                state.locateIntentTimer = null;
            }
            if (refs.locateButton) {
                refs.locateButton.classList.toggle("is-loading", state.locating);
                refs.locateButton.disabled = state.locating;
            }
        }

        function renderTimeline() {
            if (!refs.timelineList) {
                return;
            }

            if (!state.routeStops.length) {
                if (refs.timelineTitle) {
                    refs.timelineTitle.textContent = "等待路线生成";
                }

                refs.timelineList.innerHTML = `
                    <div class="travel-map-timeline-item is-current">
                        <span class="travel-map-timeline-index"><i class="bi bi-geo"></i></span>
                        <div class="travel-map-timeline-body">
                            <strong>默认定位状态</strong>
                            <span class="travel-map-timeline-meta">等待输入路线后开始绘制</span>
                        </div>
                    </div>
                `;
                return;
            }

            const activeStop = resolveActiveStop();
            if (refs.timelineTitle) {
                refs.timelineTitle.textContent = activeStop ? `下一站 · ${activeStop.name}` : "路线时间轴";
            }

            refs.timelineList.innerHTML = state.routeStops.map((stop, index) => {
                const phase = getPhase(index);
                const phaseLabel = phase === "active" ? "进行中" : phase === "visited" ? "已到达" : "待前往";
                return `
                    <button type="button" class="travel-map-timeline-item ${phase === "active" ? "is-current" : ""} ${phase === "visited" ? "is-visited" : ""}" data-stop-id="${stop.id}">
                        <span class="travel-map-timeline-index">${index + 1}</span>
                        <span class="travel-map-timeline-body">
                            <strong>${stop.name}</strong>
                            <span class="travel-map-timeline-meta">第 ${stop.dayIndex + 1} 天 · ${phaseLabel}</span>
                        </span>
                    </button>
                `;
            }).join("");

            refs.timelineList.querySelectorAll("[data-stop-id]").forEach((button) => {
                button.addEventListener("click", () => {
                    const stop = state.routeStops.find((item) => item.id === button.dataset.stopId);
                    if (stop && state.map) {
                        state.map.flyTo([stop.latitude, stop.longitude], Math.max(state.map.getZoom(), 15), {
                            duration: 1.1
                        });
                    }
                });
            });
        }

        function renderRoute() {
            if (!state.stopLayer || !state.lineLayer) {
                return;
            }

            state.stopLayer.clearLayers();
            state.lineLayer.clearLayers();

            if (!state.routeStops.length) {
                renderTimeline();
                hideDestinationPanel();
                if (refs.companionBubble) {
                    refs.companionBubble.classList.add("is-hidden");
                }
                return;
            }

            const latLngs = state.routeStops.map((stop) => [stop.latitude, stop.longitude]);

            L.polyline(latLngs, {
                color: "#2563eb",
                weight: 4,
                opacity: 0.92,
                dashArray: "10 12",
                lineJoin: "round"
            }).addTo(state.lineLayer);

            state.routeStops.forEach((stop, index) => {
                const marker = L.marker([stop.latitude, stop.longitude], {
                    icon: L.divIcon({
                        className: "travel-stop-icon-wrapper",
                        html: createMarkerHtml(index, getPhase(index)),
                        iconSize: [34, 34],
                        iconAnchor: [17, 30]
                    })
                });

                marker.on("click", () => {
                    showDestinationPanel(stop, { autoNarrate: false });
                    if (state.map) {
                        state.map.flyTo([stop.latitude, stop.longitude], Math.max(state.map.getZoom(), 15), {
                            duration: 1.1
                        });
                    }
                });

                marker.addTo(state.stopLayer);
            });

            renderTimeline();

            if (state.routeStops.length === 1) {
                state.map.flyTo(latLngs[0], 15, { duration: 1.1 });
            } else {
                const isCompactViewport = window.innerWidth <= 768;
                state.map.flyToBounds(latLngs, {
                    paddingTopLeft: isCompactViewport ? [32, 220] : [290, 108],
                    paddingBottomRight: isCompactViewport ? [32, 190] : [84, 210],
                    duration: 1.1
                });
            }
        }

        function renderUserPosition(position, shouldFly) {
            if (!state.userLayer) {
                return;
            }

            state.currentPosition = position;
            state.userLayer.clearLayers();

            const marker = L.marker([position.latitude, position.longitude], {
                icon: L.divIcon({
                    className: "travel-user-marker-wrapper",
                    html: '<div class="travel-user-pin"></div>',
                    iconSize: [24, 24],
                    iconAnchor: [12, 12]
                })
            });

            marker.addTo(state.userLayer);

            if (shouldFly && state.map) {
                state.map.flyTo(
                    [position.latitude, position.longitude],
                    Math.max(16, state.map.getZoom()),
                    { duration: 1.25, easeLinearity: 0.25 }
                );
            }
        }

        function resolveActiveStop() {
            if (!state.routeStops.length) {
                return null;
            }
            return state.routeStops[Math.min(state.currentStopIndex, state.routeStops.length - 1)] || null;
        }

        function setSuggestionContext(stop) {
            if (refs.suggestionInput) {
                refs.suggestionInput.dataset.contextStop = stop ? stop.name : "";
            }
        }

        function setDestinationSourceState(mode, label) {
            if (!refs.destinationSource) {
                return;
            }

            refs.destinationSource.classList.remove("is-loading", "is-live", "is-fallback");
            if (mode) {
                refs.destinationSource.classList.add(`is-${mode}`);
            }
            refs.destinationSource.textContent = label || "等待生成";
        }

        function renderDestinationCards(items) {
            return items.map((item) => `
                <article class="destination-place-card">
                    <div class="destination-placeholder">${item.image}</div>
                    <strong>${item.name}</strong>
                    <p>${item.desc}</p>
                    <div class="destination-place-card-meta">
                        <span><i class="bi bi-star-fill"></i> ${item.rating || "推荐"}</span>
                        <span><i class="bi bi-image"></i> 图片占位</span>
                    </div>
                </article>
            `).join("");
        }

        function renderDestinationRoute(items) {
            return `
                <div class="destination-route-list">
                    ${items.map((item, index) => `
                        <article class="destination-route-item">
                            <strong>${index + 1}. ${item.title}</strong>
                            <p>${item.desc}</p>
                        </article>
                    `).join("")}
                </div>
            `;
        }

        function renderDestinationSkeleton() {
            const skeleton = `
                <div class="destination-skeleton">
                    <div class="destination-skeleton-line short"></div>
                    <div class="destination-skeleton-card"></div>
                    <div class="destination-skeleton-card"></div>
                    <div class="destination-skeleton-card"></div>
                </div>
            `;

            if (refs.routePanel) {
                refs.routePanel.innerHTML = skeleton;
            }
            if (refs.narrationText) {
                refs.narrationText.textContent = "AI 伴游正在生成更贴合当前景点与人设的现场讲解…";
            }
            if (refs.thread) {
                refs.thread.innerHTML = "";
                appendThreadBubble("system", "正在调用 nanobot 生成当前景点的伴游讲解与游览步骤，请稍候。");
            }
            setDestinationSourceState("loading", "nanobot 生成中");
        }

        async function fetchDestinationCompanion(stop, context) {
            const persona = refs.voicePack ? refs.voicePack.value : "guide";
            const response = await fetch("/api/destination_companion", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    stop_name: stop.name,
                    persona,
                    weather_text: context && context.weatherText ? context.weatherText : "",
                    description: stop.description || "",
                    lat: stop.latitude,
                    lng: stop.longitude
                })
            });

            if (!response.ok) {
                throw new Error("AI 伴游接口请求失败");
            }

            return response.json();
        }

        function switchTab(tabName) {
            state.activeTab = tabName;
            refs.destinationTabs.forEach((button) => {
                button.classList.toggle("is-active", button.dataset.destinationTab === tabName);
            });

            const panels = {
                route: refs.routePanel,
                food: refs.foodPanel,
                photo: refs.photoPanel
            };

            Object.entries(panels).forEach(([key, panel]) => {
                if (panel) {
                    panel.classList.toggle("is-active", key === tabName);
                }
            });
        }

        function appendThreadBubble(kind, text) {
            if (!refs.thread) {
                return;
            }

            const bubble = document.createElement("div");
            bubble.className = `destination-agent-bubble ${kind}`;
            bubble.textContent = text;
            refs.thread.appendChild(bubble);
            refs.thread.scrollTop = refs.thread.scrollHeight;
        }

        function pickVoice() {
            if (!window.speechSynthesis) {
                return null;
            }

            const voices = window.speechSynthesis.getVoices();
            if (!voices.length) {
                return null;
            }

            return voices.find((voice) => /zh|Chinese|中文/i.test(voice.lang + voice.name)) || voices[0];
        }

        function stopNarration() {
            if (window.speechSynthesis) {
                window.speechSynthesis.cancel();
            }
            if (refs.narrationToggle) {
                refs.narrationToggle.textContent = "播放讲解";
            }
        }

        function playNarration() {
            if (!state.activeDestination || !refs.narrationToggle) {
                return;
            }

            if (!window.speechSynthesis || typeof SpeechSynthesisUtterance === "undefined") {
                refs.narrationToggle.textContent = "当前浏览器不支持朗读";
                return;
            }

            stopNarration();

            const utterance = new SpeechSynthesisUtterance(state.activeDestination.narration);
            const packKey = refs.voicePack ? refs.voicePack.value : "guide";
            const pack = VOICE_PACKS[packKey] || VOICE_PACKS.guide;
            const voice = pickVoice();

            utterance.lang = "zh-CN";
            utterance.rate = pack.rate;
            utterance.pitch = pack.pitch;
            if (voice) {
                utterance.voice = voice;
            }

            utterance.onend = () => {
                refs.narrationToggle.textContent = "重新播放";
            };

            refs.narrationToggle.textContent = "讲解播放中";
            window.speechSynthesis.speak(utterance);
        }

        function applyDestinationContent(stop, fallbackDetail, payload, context) {
            const routeSteps = Array.isArray(payload?.route_steps) && payload.route_steps.length
                ? payload.route_steps
                : fallbackDetail.route;
            const narration = String(payload?.narration || fallbackDetail.narration || "").trim();
            const tips = Array.isArray(payload?.tips) ? payload.tips.filter(Boolean) : [];
            const isFallback = !!payload?.fallback;

            state.activeDestination = {
                ...fallbackDetail,
                name: stop.name,
                description: stop.description || narration,
                route: routeSteps,
                narration
            };

            state.destinationContextSummary = [
                narration,
                routeSteps.slice(0, 3).map((item, index) => `${index + 1}. ${item.title}：${item.desc}`).join("；"),
                tips.length ? `补充提醒：${tips.join("；")}` : ""
            ].filter(Boolean).join("\n");

            if (refs.destinationTitle) {
                refs.destinationTitle.textContent = stop.name;
            }
            if (refs.destinationSubtitle) {
                refs.destinationSubtitle.textContent = `${fallbackDetail.dwell} · ${payload?.summary || "进入景点后可查看微观路线、美食与拍照建议。"} `;
            }
            if (refs.routePanel) {
                refs.routePanel.innerHTML = renderDestinationRoute(routeSteps);
            }
            if (refs.foodPanel) {
                refs.foodPanel.innerHTML = `<div class="destination-card-grid">${renderDestinationCards(fallbackDetail.foods)}</div>`;
            }
            if (refs.photoPanel) {
                refs.photoPanel.innerHTML = `<div class="destination-card-grid">${renderDestinationCards(fallbackDetail.photos)}</div>`;
            }
            if (refs.narrationText) {
                refs.narrationText.textContent = narration;
            }
            if (refs.thread) {
                refs.thread.innerHTML = "";
                appendThreadBubble(
                    "system",
                    payload?.summary || `已切换到 ${stop.name} 的沉浸讲解模式，你可以继续追问历史、路线、美食或拍照建议。`
                );
                appendThreadBubble(
                    "system",
                    isFallback
                        ? "当前展示的是本地兜底讲解，说明 nanobot 结构化结果还没稳定返回。"
                        : "当前内容由 nanobot 实时生成，你可以切换人设后重新生成讲解。"
                );
                if (tips.length) {
                    appendThreadBubble("system", `现场提示：${tips.join("；")}`);
                }
            }
            if (refs.destinationWeather) {
                refs.destinationWeather.innerHTML = context && context.weatherText ? context.weatherText : "正在同步天气";
            }
            setDestinationSourceState(isFallback ? "fallback" : "live", isFallback ? "本地兜底内容" : "nanobot 实时生成");
        }

        function showDestinationPanel(stop, context) {
            const detail = getDestinationKnowledge(stop.name);
            const requestId = ++state.destinationRequestId;
            state.activeRouteStop = {
                latitude: stop.latitude,
                longitude: stop.longitude,
                name: stop.name
            };

            if (refs.destinationPanel) {
                refs.destinationPanel.classList.remove("is-hidden");
            }
            if (refs.companionBubble) {
                refs.companionBubble.classList.remove("is-hidden");
            }

            setSuggestionContext(stop);
            switchTab("route");
            renderDestinationSkeleton();
            applyWeatherToPanel(state.latestWeather);

            fetchDestinationCompanion(stop, context || {})
                .then((payload) => {
                    if (requestId !== state.destinationRequestId) {
                        return;
                    }
                    applyDestinationContent(stop, detail, payload, context || {});
                    const weatherPosition = state.currentPosition || {
                        latitude: stop.latitude,
                        longitude: stop.longitude
                    };
                    return syncRealtimeWeather(weatherPosition, { applyToPanel: true, applyToSuggestion: true });
                })
                .then(() => {
                    if (!context || context.autoNarrate !== false) {
                        playNarration();
                    }
                })
                .catch(() => {
                    if (requestId !== state.destinationRequestId) {
                        return;
                    }
                    applyDestinationContent(stop, detail, {
                        summary: `${stop.name} 的实时讲解暂时未返回，先为你展示本地伴游版本。`,
                        fallback: true,
                        source: "fallback"
                    }, context || {});
                    if (!context || context.autoNarrate !== false) {
                        playNarration();
                    }
                });

        }

        function hideDestinationPanel() {
            if (refs.destinationPanel) {
                refs.destinationPanel.classList.add("is-hidden");
            }
            stopNarration();
        }

        function buildContextualPrompt(rawText, sourceKind) {
            const trimmed = String(rawText || "").trim();
            if (!trimmed) {
                return "";
            }

            const activeStop = state.activeDestination || resolveActiveStop();
            if (!activeStop) {
                return trimmed;
            }

            const persona = getVoicePackMeta(refs.voicePack ? refs.voicePack.value : "guide").persona;
            const contextSummary = state.destinationContextSummary ? `\n当前到站讲解上下文：${state.destinationContextSummary}` : "";

            if (sourceKind === "arrival") {
                return `我现在已经到达 ${activeStop.name}，当前 AI 伴游人设是 ${persona}。${contextSummary}\n请作为 AI 伴游，用更具体、更有条理的方式回答：${trimmed}`;
            }

            return `我当前正在前往 ${activeStop.name}，请结合当前位置、天气和后续路线回答：${trimmed}${contextSummary ? `\n补充上下文：${state.destinationContextSummary}` : ""}`;
        }

        function sendQuestionFromInput(inputElement, sourceKind) {
            if (!inputElement) {
                return;
            }

            const prompt = buildContextualPrompt(inputElement.value, sourceKind);
            if (!prompt) {
                return;
            }

            if (sourceKind === "arrival") {
                appendThreadBubble("user", inputElement.value.trim());
                appendThreadBubble("system", "已同步到主对话面板，正在让 AI 伴游继续补充说明。");
            }

            inputElement.value = "";

            if (typeof settings.onAgentQuestion === "function") {
                settings.onAgentQuestion(prompt);
            }
        }

        function startVoiceInput(targetInput) {
            const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
            if (!SpeechRecognition || !targetInput) {
                return;
            }

            const recognition = new SpeechRecognition();
            recognition.lang = "zh-CN";
            recognition.interimResults = false;
            recognition.maxAlternatives = 1;
            recognition.onresult = (event) => {
                const transcript = event.results[0][0].transcript || "";
                targetInput.value = transcript.trim();
                targetInput.focus();
            };
            recognition.start();
        }

        function locateUser() {
            if (state.locating) {
                return;
            }

            if (state.currentPosition && state.map) {
                renderUserPosition(state.currentPosition, true);
                return;
            }

            if (typeof settings.onLocateIntent === "function") {
                setLocateLoading(true);
                showToast("正在开启实时定位…", { persistent: true });
                const accepted = settings.onLocateIntent();
                if (accepted) {
                    state.locateIntentTimer = window.setTimeout(() => {
                        if (!state.locating) {
                            return;
                        }
                        setLocateLoading(false);
                        showToast("还没有获取到定位，请检查浏览器定位权限", { tone: "error", duration: 3200 });
                    }, 14000);
                    return;
                }
                setLocateLoading(false);
                hideToast();
            }

            if (!navigator.geolocation) {
                showToast("当前浏览器不支持定位功能", { tone: "error" });
                if (typeof settings.onLocateError === "function") {
                    settings.onLocateError("当前浏览器不支持定位");
                }
                return;
            }

            setLocateLoading(true);
            showToast("正在获取你的位置…", { persistent: true });

            queryLocationPermissionState().then((permissionState) => {
                if (permissionState === "denied") {
                    setLocateLoading(false);
                    showToast("定位权限已关闭，请在浏览器设置中开启后重试", { tone: "error", duration: 3200 });
                    if (typeof settings.onLocateError === "function") {
                        settings.onLocateError("定位权限已关闭，请开启后重试");
                    }
                    return;
                }

                if (state.localWatchId != null) {
                    navigator.geolocation.clearWatch(state.localWatchId);
                    state.localWatchId = null;
                }

                state.localWatchId = navigator.geolocation.watchPosition(
                    (position) => {
                        const normalized = {
                            latitude: position.coords.latitude,
                            longitude: position.coords.longitude
                        };
                        setLocateLoading(false);
                        hideToast();
                        renderUserPosition(normalized, true);
                        showToast("已定位到你的当前位置", { tone: "success", duration: 1800 });
                        if (typeof settings.onPositionResolved === "function") {
                            settings.onPositionResolved(normalized);
                        }
                    },
                    (error) => {
                        setLocateLoading(false);
                        const message = error && error.code === 1
                            ? "定位授权被拒绝，请在浏览器里允许位置访问"
                            : error && error.code === 2
                                ? "当前位置获取失败，请检查设备定位服务"
                                : "定位超时，请稍后再试";
                        showToast(message, { tone: "error", duration: 3200 });
                        if (typeof settings.onLocateError === "function") {
                            settings.onLocateError(message);
                        }
                    },
                    {
                        enableHighAccuracy: true,
                        timeout: 12000,
                        maximumAge: 0
                    }
                );
            });
        }

        function bindEvents() {
            refs.modeButtons.forEach((button) => {
                button.addEventListener("click", () => {
                    setBaseMode(button.dataset.mapMode);
                });
            });

            if (refs.locateButton) {
                refs.locateButton.addEventListener("click", locateUser);
            }

            if (refs.timelineToggle) {
                refs.timelineToggle.addEventListener("click", () => {
                    setTimelineCollapsed(!state.timelineCollapsed);
                });
            }

            if (refs.suggestionSend) {
                refs.suggestionSend.addEventListener("click", () => {
                    sendQuestionFromInput(refs.suggestionInput, "suggestion");
                });
            }

            if (refs.suggestionInput) {
                refs.suggestionInput.addEventListener("keydown", (event) => {
                    if (event.key === "Enter") {
                        event.preventDefault();
                        sendQuestionFromInput(refs.suggestionInput, "suggestion");
                    }
                });
            }

            if (refs.suggestionVoice) {
                refs.suggestionVoice.addEventListener("click", () => {
                    startVoiceInput(refs.destinationPanel && !refs.destinationPanel.classList.contains("is-hidden")
                        ? refs.destinationInput
                        : refs.suggestionInput);
                });
            }

            if (refs.companionBubble) {
                refs.companionBubble.addEventListener("click", () => {
                    if (refs.destinationPanel) {
                        refs.destinationPanel.classList.toggle("is-hidden");
                    }
                });
            }

            if (refs.destinationClose) {
                refs.destinationClose.addEventListener("click", hideDestinationPanel);
            }

            refs.destinationTabs.forEach((button) => {
                button.addEventListener("click", () => {
                    switchTab(button.dataset.destinationTab || "route");
                });
            });

            if (refs.destinationSend) {
                refs.destinationSend.addEventListener("click", () => {
                    sendQuestionFromInput(refs.destinationInput, "arrival");
                });
            }

            if (refs.destinationInput) {
                refs.destinationInput.addEventListener("keydown", (event) => {
                    if (event.key === "Enter") {
                        event.preventDefault();
                        sendQuestionFromInput(refs.destinationInput, "arrival");
                    }
                });
            }

            if (refs.narrationToggle) {
                refs.narrationToggle.addEventListener("click", () => {
                    if (window.speechSynthesis && window.speechSynthesis.speaking) {
                        stopNarration();
                        return;
                    }
                    playNarration();
                });
            }

            if (refs.voicePack) {
                refs.voicePack.addEventListener("change", () => {
                    if (state.activeRouteStop && state.activeRouteStop.name) {
                        showDestinationPanel({
                            name: state.activeRouteStop.name,
                            latitude: state.activeRouteStop.latitude,
                            longitude: state.activeRouteStop.longitude,
                            description: state.activeDestination?.description || ""
                        }, {
                            weatherText: refs.destinationWeather ? refs.destinationWeather.textContent.trim() : "",
                            autoNarrate: false
                        });
                    }
                });
            }
        }

        const api = {
            init() {
                if (state.ready) {
                    if (state.map) {
                        window.setTimeout(() => state.map.invalidateSize(), 80);
                    }
                    return;
                }

                initMap();
                bindEvents();
                renderTimeline();
                setTimelineCollapsed(false);
                state.ready = true;
            },
            setRoute(routes, context) {
                state.routeStops = flattenRoutes(routes);
                state.currentStopIndex = Math.max(0, Math.min(
                    (context && Number.isFinite(context.currentStopIndex)) ? context.currentStopIndex : 0,
                    Math.max(state.routeStops.length - 1, 0)
                ));
                state.activeDestination = null;
                if (refs.companionBubble) {
                    refs.companionBubble.classList.add("is-hidden");
                }
                hideDestinationPanel();
                renderRoute();
                setSuggestionContext(resolveActiveStop());
            },
            setCurrentStopIndex(index) {
                state.currentStopIndex = Math.max(0, Math.min(index, Math.max(state.routeStops.length - 1, 0)));
                renderRoute();
            },
            updateUserPosition(position, options) {
                if (!position || !Number.isFinite(position.latitude) || !Number.isFinite(position.longitude)) {
                    return;
                }
                setLocateLoading(false);
                hideToast();
                renderUserPosition(position, !!(options && options.fly));
                syncRealtimeWeather(position, {
                    applyToSuggestion: true,
                    applyToPanel: !!state.activeDestination
                });
            },
            focusStop(stopId) {
                const stop = state.routeStops.find((item) => item.id === stopId) || resolveActiveStop();
                if (stop && state.map) {
                    state.map.flyTo([stop.latitude, stop.longitude], Math.max(state.map.getZoom(), 15), {
                        duration: 1.05
                    });
                }
            },
            showDestinationPanel(stop, context) {
                if (!stop) {
                    return;
                }
                showDestinationPanel(stop, context || {});
            },
            hideDestinationPanel,
            stopNarration
        };

        return api;
    }

    window.createTravelMapAgent = createTravelMapAgent;
})();
