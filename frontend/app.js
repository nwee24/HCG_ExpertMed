(() => {
  const MAX_SELECTED_SYMPTOMS = 50;
  const INITIAL_GROUP_LIMIT = 12;
  const SVG_NS = "http://www.w3.org/2000/svg";

  const GROUP_ICONS = {
    all: "stethoscope",
    ho_hap: "lungs",
    tieu_hoa: "stomach",
    than_kinh: "brain",
    da: "skin",
  };

  let allSymptoms = [];
  let allGroups = [];
  let activeGroupFilter = "all";
  let step2ActiveGroupFilter = "all";
  let expandedGroups = new Set();
  let searchExpanded = false;
  let selectedIds = new Set();
  let pendingConfirmed = {};
  let step2RedrawFn = null;
  let currentSessionId = null;
  let currentQuestionSymptomId = null;
  let activeStep = 1;
  let isLoadingRequest = false;
  let latestResultData = null;

  const workspaceGrid = document.getElementById("workspaceGrid");
  const heroCard = document.getElementById("heroCard");
  const mobileStepLabel = document.getElementById("mobileStepLabel");
  const mobileStepCount = document.getElementById("mobileStepCount");
  const stepNodes = [
    document.getElementById("stepNode1"),
    document.getElementById("stepNode2"),
    document.getElementById("stepNode3"),
    document.getElementById("stepNode4"),
  ];
  const stepTriggers = [
    document.getElementById("stepTrigger1"),
    document.getElementById("stepTrigger2"),
    document.getElementById("stepTrigger3"),
    document.getElementById("stepTrigger4"),
  ];
  const stepSections = [
    document.getElementById("step1Section"),
    document.getElementById("step2Section"),
    document.getElementById("step3Section"),
    document.getElementById("step4Section"),
  ];

  const sidebarContent = document.getElementById("sidebarContent");
  const step2AddCard = document.getElementById("step2AddCard");
  const step2SymptomSearchEl = document.getElementById("step2SymptomSearch");
  const step2GroupTabsEl = document.getElementById("step2GroupTabs");
  const step2SymptomListEl = document.getElementById("step2SymptomList");
  const btnHowItWorks = document.getElementById("btnHowItWorks");
  const howItWorksDialog = document.getElementById("howItWorksDialog");
  const btnCloseHowDialog = document.getElementById("btnCloseHowDialog");

  const errorToast = document.getElementById("errorToast");
  const errorToastText = document.getElementById("errorToastText");
  const btnCloseError = document.getElementById("btnCloseError");
  const loadingSkeleton = document.getElementById("loadingSkeleton");
  const redFlagSection = document.getElementById("redFlagSection");

  const symptomTextEl = document.getElementById("symptomText");
  const charCounterEl = document.getElementById("charCounter");
  const selectedTray = document.getElementById("selectedTray");
  const selectedTrayTitle = document.getElementById("selectedTrayTitle");
  const selectedTrayList = document.getElementById("selectedTrayList");
  const symptomSearchEl = document.getElementById("symptomSearch");
  const groupTabsEl = document.getElementById("groupTabs");
  const symptomPickerEl = document.getElementById("symptomPicker");
  const btnContinue = document.getElementById("btnContinue");

  const thirdPersonStep2 = document.getElementById("thirdPersonStep2");
  const vagueNoticeStep2 = document.getElementById("vagueNoticeStep2");
  const oosNoticeStep2 = document.getElementById("oosNoticeStep2");
  const confirmChipsContainer = document.getElementById("confirmChipsContainer");
  const ignoredBlock = document.getElementById("ignoredBlock");
  const ignoredChipsContainer = document.getElementById("ignoredChipsContainer");
  const suggestedCard = document.getElementById("suggestedCard");
  const suggestedChipsContainer = document.getElementById("suggestedChipsContainer");
  const unrecognizedAccordionWrap = document.getElementById("unrecognizedAccordionWrap");
  const btnToggleUnrecognized = document.getElementById("btnToggleUnrecognized");
  const unrecognizedPanel = document.getElementById("unrecognizedPanel");
  const unrecognizedText = document.getElementById("unrecognizedText");
  const btnConfirmProceed = document.getElementById("btnConfirmProceed");
  const btnBackToStep1 = document.getElementById("btnBackToStep1");

  const questionStepLabel = document.getElementById("questionStepLabel");
  const miniProgressFill = document.getElementById("miniProgressFill");
  const questionText = document.getElementById("questionText");
  const btnYes = document.getElementById("btnYes");
  const btnNo = document.getElementById("btnNo");
  const btnUnknown = document.getElementById("btnUnknown");
  const btnBackToStep2 = document.getElementById("btnBackToStep2");
  const btnFinish = document.getElementById("btnFinish");

  const priorityEmergencyNote = document.getElementById("priorityEmergencyNote");
  const thirdPersonStep4 = document.getElementById("thirdPersonStep4");
  const unverifiedBadge = document.getElementById("unverifiedBadge");
  const insufficientCard = document.getElementById("insufficientCard");
  const insufficientText = document.getElementById("insufficientText");
  const diseasesContainer = document.getElementById("diseasesContainer");
  const btnPrint = document.getElementById("btnPrint");
  const btnStartOver = document.getElementById("btnStartOver");

  function clearChildren(el) {
    while (el.firstChild) {
      el.removeChild(el.firstChild);
    }
  }

  function createEl(tag, text, className) {
    const el = document.createElement(tag);
    if (text !== undefined && text !== null) {
      el.textContent = String(text);
    }
    if (className) {
      el.className = className;
    }
    return el;
  }

  function createSpriteIcon(iconId, className = "icon") {
    const svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("class", className);
    svg.setAttribute("aria-hidden", "true");
    const useEl = document.createElementNS(SVG_NS, "use");
    useEl.setAttribute("href", `/static/icons.svg#${iconId}`);
    svg.appendChild(useEl);
    return svg;
  }

  function translateServerError(rawDetail, fallbackMsg) {
    if (!rawDetail || typeof rawDetail !== "string") {
      return fallbackMsg;
    }
    const lower = rawDetail.toLowerCase();
    if (lower.includes("not found") || lower.includes("hết hạn")) {
      return "Phiên làm việc đã hết hạn hoặc không tồn tại. Vui lòng quay lại bước mô tả để bắt đầu mới.";
    }
    if (lower.includes("failed to fetch") || lower.includes("network")) {
      return "Không kết nối được tới máy chủ. Vui lòng kiểm tra máy chủ và thử lại.";
    }
    if (lower === "internal server error") {
      return "Máy chủ gặp sự cố tạm thời, vui lòng thử lại sau ít phút.";
    }
    return rawDetail;
  }

  function showError(msg) {
    if (!msg) {
      errorToast.classList.add("hidden");
      errorToastText.textContent = "";
      return;
    }
    errorToastText.textContent = msg;
    errorToast.classList.remove("hidden");
  }

  function setLoading(isLoading) {
    isLoadingRequest = isLoading;
    loadingSkeleton.classList.toggle("hidden", !isLoading);
    btnContinue.disabled = isLoading || (!symptomTextEl.value.trim() && selectedIds.size === 0);
    btnConfirmProceed.disabled = isLoading;
    btnYes.disabled = isLoading;
    btnNo.disabled = isLoading;
    btnUnknown.disabled = isLoading;
    btnFinish.disabled = isLoading;
  }

  function updateStep1Controls() {
    const text = symptomTextEl.value;
    charCounterEl.textContent = `${text.length}/2000`;
    btnContinue.disabled = isLoadingRequest || (!text.trim() && selectedIds.size === 0);
  }

  function getSymptomById(symId) {
    return allSymptoms.find((s) => s.id === symId) || null;
  }

  function getSymptomName(symId) {
    const found = getSymptomById(symId);
    return found ? found.name : symId;
  }

  function getSymptomShortName(sym) {
    return sym.short_name || sym.name;
  }

  function makeSidebarCard(titleText, iconId) {
    const card = createEl("section", null, "sidebar-card");
    const head = createEl("div", null, "sidebar-head");
    head.appendChild(createSpriteIcon(iconId));
    head.appendChild(createEl("span", titleText));
    card.appendChild(head);
    return card;
  }

  function renderSidebar() {
    if (!sidebarContent) return;
    clearChildren(sidebarContent);

    if (activeStep === 1) {
      const howCard = makeSidebarCard("Cách hoạt động", "book-open");
      const ulHow = createEl("ul", null, "sidebar-list");
      [
        ["stethoscope", "Bạn mô tả triệu chứng hoặc chọn nhanh bên cạnh."],
        ["help-circle", "Hệ thống kiểm tra lại và hỏi thêm nếu cần."],
        ["heart-pulse", "Đưa ra gợi ý tham khảo kèm dấu hiệu cần lưu ý."],
      ].forEach(([ico, txt]) => {
        const li = createEl("li", null, "sidebar-row");
        li.appendChild(createSpriteIcon(ico));
        li.appendChild(createEl("span", txt));
        ulHow.appendChild(li);
      });
      howCard.appendChild(ulHow);
      sidebarContent.appendChild(howCard);

      const tipsCard = makeSidebarCard("Mẹo mô tả", "info");
      const ulTips = createEl("ul", null, "sidebar-list");
      [
        "Nêu rõ triệu chứng bắt đầu từ bao lâu.",
        "Cho biết có sốt hay không, khoảng mấy độ.",
        "Chỉ rõ vùng đau hoặc khó chịu (ngực, bụng, đầu...).",
      ].forEach((tip) => {
        const li = createEl("li", null, "sidebar-row");
        li.appendChild(createSpriteIcon("check"));
        li.appendChild(createEl("span", tip));
        ulTips.appendChild(li);
      });
      tipsCard.appendChild(ulTips);
      sidebarContent.appendChild(tipsCard);

      const privNote = createEl(
        "p",
        "Quyền riêng tư: dữ liệu chỉ giữ tạm trong phiên, không lưu lại.",
        "caption"
      );
      privNote.style.margin = "8px 4px 0";
      sidebarContent.appendChild(privNote);
      return;
    }

    // Bước 2–4: đúng 2 thẻ gọn (Triệu chứng đã hiểu + Khi nào cần đi khám ngay)
    const symCard = makeSidebarCard("Triệu chứng đã hiểu", "check");
    const entries = Object.entries(pendingConfirmed || {});
    if (entries.length === 0) {
      symCard.appendChild(
        createEl("p", "Chưa có triệu chứng nào được xác nhận.", "caption")
      );
    } else {
      const pills = createEl("div", null, "sidebar-chips");
      entries.forEach(([sid, cfVal]) => {
        const sym = getSymptomById(sid);
        const labelBase = sym ? getSymptomShortName(sym) : sid;
        const isNeg = cfVal < 0;
        const isUncert = cfVal > 0 && cfVal < 1;
        const cls = isNeg
          ? "sidebar-pill is-negative"
          : isUncert
            ? "sidebar-pill is-uncertain"
            : "sidebar-pill";
        const suffix = isNeg ? " (Không)" : isUncert ? " (50%)" : "";
        const pill = createEl("span", `${labelBase}${suffix}`, cls);
        if (sym) pill.title = sym.name;
        pills.appendChild(pill);
      });
      symCard.appendChild(pills);
    }
    sidebarContent.appendChild(symCard);

    const watchCard = makeSidebarCard("Khi nào cần đi khám ngay", "clock");
    const urgentTips = [];
    if (activeStep === 4 && latestResultData && Array.isArray(latestResultData.explanation)) {
      latestResultData.explanation.forEach((exp) => {
        (exp.danger_signs_urgent || []).forEach((line) => {
          if (urgentTips.length < 4 && !urgentTips.includes(line)) {
            urgentTips.push(line);
          }
        });
      });
    }
    if (urgentTips.length === 0) {
      urgentTips.push(
        "Triệu chứng nặng dần hoặc không đỡ sau vài ngày.",
        "Sốt cao kéo dài, khó thở, đau ngực hoặc lú lẫn."
      );
    }
    const ulWatch = createEl("ul", null, "sidebar-list");
    urgentTips.forEach((t) => {
      const li = createEl("li", null, "sidebar-row");
      li.appendChild(createSpriteIcon("info"));
      li.appendChild(createEl("span", t));
      ulWatch.appendChild(li);
    });
    watchCard.appendChild(ulWatch);
    sidebarContent.appendChild(watchCard);
  }

  function setActiveStep(stepNumber) {
    activeStep = stepNumber;
    const stepNames = ["Mô tả", "Xác nhận", "Hỏi đáp", "Kết quả"];
    mobileStepLabel.textContent = `Bước ${stepNumber}/4: ${stepNames[stepNumber - 1]}`;
    mobileStepCount.textContent = `${stepNumber}/4`;
    heroCard.classList.toggle("hidden", stepNumber > 1);

    stepNodes.forEach((node, idx) => {
      const n = idx + 1;
      const isDone = n < stepNumber;
      const isActive = n === stepNumber;
      node.classList.toggle("is-active", isActive);
      node.classList.toggle("is-done", isDone);
      const dot = node.querySelector(".step-dot");
      clearChildren(dot);
      if (isDone) {
        dot.appendChild(createSpriteIcon("check", "icon"));
      } else {
        dot.textContent = String(n);
      }

      const trigger = stepTriggers[idx];
      if (trigger) {
        const canClickBack = n < stepNumber;
        trigger.disabled = !canClickBack;
        trigger.setAttribute("data-clickable", String(canClickBack));
      }
    });

    stepSections.forEach((sec, idx) => {
      sec.classList.toggle("hidden", idx + 1 !== stepNumber);
    });

    if (workspaceGrid) {
      workspaceGrid.classList.toggle("is-step-2", stepNumber === 2);
    }
    if (step2AddCard) {
      step2AddCard.classList.toggle("hidden", stepNumber !== 2);
    }
    if (stepNumber === 2) {
      renderStep2AddTabs();
      renderStep2AddChips();
    }

    renderSidebar();
  }

  function buildSymptomGroupLookup() {
    const map = {};
    allGroups.forEach((g) => {
      (g.diseases || []).forEach((d) => {
        (d.typical_symptoms || []).forEach((sid) => {
          if (!map[sid]) map[sid] = new Set();
          map[sid].add(g.group_id);
        });
      });
    });
    return map;
  }

  function renderSelectedTray() {
    clearChildren(selectedTrayList);
    if (selectedIds.size === 0) {
      selectedTray.classList.add("hidden");
      return;
    }
    selectedTray.classList.remove("hidden");
    selectedTrayTitle.textContent = `Đã chọn (${selectedIds.size})`;
    selectedIds.forEach((sid) => {
      const sym = getSymptomById(sid);
      const label = sym ? getSymptomShortName(sym) : sid;
      const pill = createEl("span", null, "selected-pill");
      if (sym) pill.title = sym.name;
      pill.appendChild(createSpriteIcon("check", "icon icon-check"));
      pill.appendChild(createEl("span", label));

      const btnRemove = createEl("button", null, "chip-mini-btn");
      btnRemove.type = "button";
      btnRemove.style.minWidth = "32px";
      btnRemove.style.minHeight = "32px";
      btnRemove.style.padding = "0 6px";
      btnRemove.setAttribute("aria-label", `Bỏ chọn ${sym ? sym.name : sid}`);
      btnRemove.appendChild(createSpriteIcon("x"));
      btnRemove.addEventListener("click", () => {
        selectedIds.delete(sid);
        renderSelectedTray();
        renderSymptomPicker();
        updateStep1Controls();
      });
      pill.appendChild(btnRemove);
      selectedTrayList.appendChild(pill);
    });
  }

  function buildGroupTabItems() {
    const symGroups = buildSymptomGroupLookup();
    return [{ id: "all", label: "Tất cả", count: allSymptoms.length }].concat(
      allGroups.map((g) => {
        const count = allSymptoms.filter(
          (s) => symGroups[s.id] && symGroups[s.id].has(g.group_id)
        ).length;
        return {
          id: g.group_id,
          label: g.group_name.replace("Nhóm bệnh ", ""),
          count,
        };
      })
    );
  }

  function renderGroupTabs() {
    clearChildren(groupTabsEl);
    const tabs = buildGroupTabItems();

    tabs.forEach((tab) => {
      const btn = createEl(
        "button",
        null,
        "tab-btn" + (activeGroupFilter === tab.id ? " is-active" : "")
      );
      btn.type = "button";
      btn.setAttribute("role", "tab");
      btn.setAttribute("aria-selected", String(activeGroupFilter === tab.id));
      btn.appendChild(createSpriteIcon(GROUP_ICONS[tab.id] || "stethoscope"));
      btn.appendChild(createEl("span", `${tab.label} ${tab.count}`));
      btn.addEventListener("click", () => {
        activeGroupFilter = tab.id;
        renderGroupTabs();
        renderSymptomPicker();
      });
      groupTabsEl.appendChild(btn);
    });
  }

  function buildSymptomChipButton(sym, isSelected, onClick, isDisabled = false) {
    const chip = createEl("button", null, "chip" + (isSelected ? " is-selected" : ""));
    chip.type = "button";
    chip.title = sym.name;
    chip.disabled = isDisabled;
    chip.setAttribute("aria-pressed", String(isSelected));
    if (isSelected) {
      chip.appendChild(createSpriteIcon("check"));
    }
    chip.appendChild(createEl("span", getSymptomShortName(sym), "chip-text"));
    chip.addEventListener("click", onClick);
    return chip;
  }

  function createUniformSymptomChip(sym) {
    const isSelected = selectedIds.has(sym.id);
    return buildSymptomChipButton(sym, isSelected, () => {
      if (selectedIds.has(sym.id)) {
        selectedIds.delete(sym.id);
      } else {
        if (selectedIds.size >= MAX_SELECTED_SYMPTOMS) {
          showError(`Bạn chỉ chọn được tối đa ${MAX_SELECTED_SYMPTOMS} triệu chứng.`);
          return;
        }
        selectedIds.add(sym.id);
      }
      showError("");
      renderSelectedTray();
      renderSymptomPicker();
      updateStep1Controls();
    });
  }

  function expandConfirmedImplies(startId, cfVal = 1.0) {
    const visited = new Set([startId]);
    const queue = [startId];
    while (queue.length > 0) {
      const currId = queue.shift();
      const sym = getSymptomById(currId);
      if (!sym || !Array.isArray(sym.implies)) continue;
      sym.implies.forEach((impliedId) => {
        if (!getSymptomById(impliedId)) return;
        const prev = pendingConfirmed[impliedId];
        if (prev === undefined || prev < cfVal) {
          pendingConfirmed[impliedId] = cfVal;
        }
        if (!visited.has(impliedId)) {
          visited.add(impliedId);
          queue.push(impliedId);
        }
      });
    }
  }

  function renderStep2AddTabs() {
    if (!step2GroupTabsEl) return;
    clearChildren(step2GroupTabsEl);
    const tabs = buildGroupTabItems();

    tabs.forEach((tab) => {
      const isActive = step2ActiveGroupFilter === tab.id;
      const btn = createEl(
        "button",
        tab.label,
        "step2-tab-btn" + (isActive ? " is-active" : "")
      );
      btn.type = "button";
      btn.setAttribute("role", "tab");
      btn.setAttribute("aria-selected", String(isActive));
      btn.addEventListener("click", () => {
        step2ActiveGroupFilter = tab.id;
        renderStep2AddTabs();
        renderStep2AddChips();
      });
      step2GroupTabsEl.appendChild(btn);
    });
  }

  function renderStep2AddChips() {
    if (!step2SymptomListEl) return;
    clearChildren(step2SymptomListEl);
    const query = (step2SymptomSearchEl ? step2SymptomSearchEl.value : "").trim().toLowerCase();
    const symGroups = buildSymptomGroupLookup();

    const filtered = allSymptoms.filter((s) => {
      if (step2ActiveGroupFilter !== "all") {
        if (!symGroups[s.id] || !symGroups[s.id].has(step2ActiveGroupFilter)) {
          return false;
        }
      }
      if (!query) return true;
      return (
        s.name.toLowerCase().includes(query) ||
        (s.short_name || "").toLowerCase().includes(query) ||
        s.id.toLowerCase().includes(query)
      );
    });

    if (filtered.length === 0) {
      step2SymptomListEl.appendChild(createEl("p", "Không tìm thấy triệu chứng phù hợp.", "caption"));
      return;
    }

    const grid = createEl("div", null, "step2-add-grid");
    filtered.forEach((sym) => {
      const alreadyConfirmed = Object.prototype.hasOwnProperty.call(pendingConfirmed, sym.id);
      const chip = buildSymptomChipButton(
        sym,
        alreadyConfirmed,
        () => {
          if (Object.prototype.hasOwnProperty.call(pendingConfirmed, sym.id)) return;
          if (Object.keys(pendingConfirmed).length >= MAX_SELECTED_SYMPTOMS) {
            showError(`Bạn chỉ chọn được tối đa ${MAX_SELECTED_SYMPTOMS} triệu chứng.`);
            return;
          }
          showError("");
          pendingConfirmed[sym.id] = 1.0;
          expandConfirmedImplies(sym.id, 1.0);
          if (typeof step2RedrawFn === "function") {
            step2RedrawFn();
          }
          renderSidebar();
          renderStep2AddChips();
        },
        alreadyConfirmed
      );
      grid.appendChild(chip);
    });
    step2SymptomListEl.appendChild(grid);
  }

  function renderChipSection(titleText, list, groupKey, isExpanded, onToggleExpand) {
    if (!list || list.length === 0) return;
    const sec = createEl("div", null, "symptom-group-block");
    if (titleText) {
      sec.appendChild(createEl("h3", `${titleText} (${list.length})`, "group-heading"));
    }
    const visible = isExpanded ? list : list.slice(0, INITIAL_GROUP_LIMIT);
    const grid = createEl("div", null, "chips-grid");
    visible.forEach((sym) => grid.appendChild(createUniformSymptomChip(sym)));
    sec.appendChild(grid);

    if (list.length > INITIAL_GROUP_LIMIT && !isExpanded) {
      const rem = list.length - INITIAL_GROUP_LIMIT;
      const btnMore = createEl("button", `Xem thêm ${rem} triệu chứng`, "btn btn-outline btn-sm show-more-btn");
      btnMore.type = "button";
      btnMore.addEventListener("click", onToggleExpand);
      sec.appendChild(btnMore);
    }
    symptomPickerEl.appendChild(sec);
  }

  function renderSymptomPicker() {
    clearChildren(symptomPickerEl);
    const q = symptomSearchEl.value.trim().toLowerCase();
    const symGroups = buildSymptomGroupLookup();

    // Khi gõ tìm: lọc toàn bộ danh sách, không phân nhóm
    if (q) {
      const matches = allSymptoms.filter((s) => {
        const shortN = (s.short_name || "").toLowerCase();
        return (
          s.name.toLowerCase().includes(q) ||
          shortN.includes(q) ||
          s.id.toLowerCase().includes(q)
        );
      });
      if (matches.length === 0) {
        const emptyBox = createEl("div", null, "card-subtle");
        emptyBox.style.display = "flex";
        emptyBox.style.alignItems = "center";
        emptyBox.style.gap = "14px";
        const svg = document.createElementNS(SVG_NS, "svg");
        svg.setAttribute("viewBox", "0 0 96 96");
        svg.style.width = "64px";
        svg.style.height = "64px";
        svg.style.flexShrink = "0";
        svg.setAttribute("aria-hidden", "true");
        const use = document.createElementNS(SVG_NS, "use");
        use.setAttribute("href", "/static/icons.svg#illus-medical-empty");
        svg.appendChild(use);
        emptyBox.appendChild(svg);
        emptyBox.appendChild(
          createEl(
            "p",
            "Không tìm thấy triệu chứng khớp từ khóa. Bạn có thể mô tả trực tiếp ở ô phía trên.",
            "caption"
          )
        );
        symptomPickerEl.appendChild(emptyBox);
        return;
      }
      renderChipSection(`Kết quả tìm kiếm`, matches, "search", searchExpanded, () => {
        searchExpanded = true;
        renderSymptomPicker();
      });
      return;
    }

    const groupsToShow =
      activeGroupFilter === "all"
        ? allGroups
        : allGroups.filter((g) => g.group_id === activeGroupFilter);

    const renderedIds = new Set();
    groupsToShow.forEach((g) => {
      const list = allSymptoms.filter(
        (s) => symGroups[s.id] && symGroups[s.id].has(g.group_id)
      );
      list.forEach((s) => renderedIds.add(s.id));
      renderChipSection(
        g.group_name.replace("Nhóm bệnh ", ""),
        list,
        g.group_id,
        expandedGroups.has(g.group_id),
        () => {
          expandedGroups.add(g.group_id);
          renderSymptomPicker();
        }
      );
    });

    if (activeGroupFilter === "all") {
      const otherList = allSymptoms.filter((s) => !renderedIds.has(s.id));
      if (otherList.length > 0) {
        renderChipSection(
          "Dấu hiệu chung & cấp cứu",
          otherList,
          "other",
          expandedGroups.has("other"),
          () => {
            expandedGroups.add("other");
            renderSymptomPicker();
          }
        );
      }
    }
  }

  async function loadInitialCatalog() {
    try {
      const [rSym, rGrp] = await Promise.all([fetch("/api/symptoms"), fetch("/api/groups")]);
      if (!rSym.ok || !rGrp.ok) {
        throw new Error("Không tải được danh mục.");
      }
      const dSym = await rSym.json();
      const dGrp = await rGrp.json();
      allSymptoms = dSym.symptoms || [];
      allGroups = dGrp.groups || [];
      renderGroupTabs();
      renderSelectedTray();
      renderSymptomPicker();
      renderStep2AddTabs();
      renderStep2AddChips();
      renderSidebar();
    } catch (_err) {
      showError("Không tải được danh mục triệu chứng từ máy chủ. Vui lòng thử tải lại trang.");
    }
  }

  function renderRedFlags(redFlags) {
    clearChildren(redFlagSection);
    if (!redFlags || redFlags.length === 0) {
      redFlagSection.classList.add("hidden");
      return;
    }
    redFlagSection.classList.remove("hidden");

    const topRow = createEl("div", null, "alert-title");
    topRow.style.justifyContent = "space-between";
    topRow.style.flexWrap = "wrap";
    const left = createEl("div", null);
    left.style.display = "inline-flex";
    left.style.alignItems = "center";
    left.style.gap = "8px";
    left.appendChild(createSpriteIcon("alert-triangle", "icon icon-lg"));
    left.appendChild(createEl("span", "Cảnh báo dấu hiệu cần cấp cứu ngay"));
    topRow.appendChild(left);

    const callBtn = createEl("a", null, "btn btn-danger");
    callBtn.href = "tel:115";
    callBtn.appendChild(createSpriteIcon("phone"));
    callBtn.appendChild(createEl("span", "Gọi 115"));
    topRow.appendChild(callBtn);
    redFlagSection.appendChild(topRow);

    redFlags.forEach((item) => {
      const block = createEl("div", null);
      block.style.marginTop = "12px";
      const titleLine = createEl("div", null);
      titleLine.appendChild(createEl("strong", item.red_flag.name));
      if (item.label) {
        const b = createEl("span", item.label, "badge badge-draft");
        b.style.marginLeft = "8px";
        titleLine.appendChild(b);
      }
      block.appendChild(titleLine);
      block.appendChild(createEl("p", item.red_flag.message));
      block.appendChild(createEl("p", `Nơi nên đến: ${item.red_flag.department}`, "caption"));
      redFlagSection.appendChild(block);
    });
  }

  function buildConfirmCard(nameText, badgeLabel, badgeClass, badgeIcon, cardClass, actionLabel, onAction) {
    const card = createEl("div", null, "chip-status" + (cardClass ? ` ${cardClass}` : ""));
    const info = createEl("div", null, "chip-status-info");
    info.appendChild(createEl("span", nameText, "chip-status-name"));

    const pill = createEl("span", null, `status-pill ${badgeClass}`);
    if (badgeIcon) pill.appendChild(createSpriteIcon(badgeIcon));
    pill.appendChild(createEl("span", badgeLabel));
    info.appendChild(pill);
    card.appendChild(info);

    if (actionLabel && onAction) {
      const btn = createEl("button", actionLabel, "chip-mini-btn");
      btn.type = "button";
      btn.addEventListener("click", onAction);
      card.appendChild(btn);
    }
    return card;
  }

  function renderStep2Confirmation(data) {
    pendingConfirmed = { ...(data.confirmed_symptoms || {}) };
    step2ActiveGroupFilter = "all";
    if (step2SymptomSearchEl) {
      step2SymptomSearchEl.value = "";
    }
    renderRedFlags(data.red_flags || []);

    const fillNotice = (el, iconId, text) => {
      clearChildren(el);
      if (!text) {
        el.classList.add("hidden");
        return;
      }
      const row = createEl("div", null, "alert-title");
      row.style.fontWeight = "500";
      row.style.fontSize = "15px";
      row.appendChild(createSpriteIcon(iconId));
      row.appendChild(createEl("span", text));
      el.appendChild(row);
      el.classList.remove("hidden");
    };

    fillNotice(thirdPersonStep2, "info", data.third_person_notice);
    fillNotice(vagueNoticeStep2, "help-circle", data.vague_notice);
    fillNotice(
      oosNoticeStep2,
      "info",
      data.out_of_scope_notice && Object.keys(pendingConfirmed).length === 0
        ? data.out_of_scope_notice
        : null
    );

    const drawChips = () => {
      clearChildren(confirmChipsContainer);
      clearChildren(ignoredChipsContainer);
      clearChildren(suggestedChipsContainer);

      const confirmedEntries = Object.entries(pendingConfirmed);
      if (confirmedEntries.length === 0) {
        confirmChipsContainer.appendChild(
          createEl(
            "p",
            "Chưa ghi nhận triệu chứng chắc chắn nào. Hãy bấm Quay lại để bổ sung hoặc chọn gợi ý bên dưới.",
            "caption"
          )
        );
      } else {
        confirmedEntries.forEach(([symId, cfVal]) => {
          const isNeg = cfVal < 0;
          const isUncert = cfVal > 0 && cfVal < 1;
          const badgeLabel = isNeg ? "Phủ định" : isUncert ? "Không chắc (50%)" : "Chắc chắn";
          const badgeClass = isNeg ? "is-negative" : isUncert ? "is-uncertain" : "is-certain";
          const badgeIcon = isNeg ? "x" : isUncert ? "clock" : "check";
          confirmChipsContainer.appendChild(
            buildConfirmCard(
              getSymptomName(symId),
              badgeLabel,
              badgeClass,
              badgeIcon,
              "",
              "Bỏ",
              () => {
                delete pendingConfirmed[symId];
                drawChips();
                renderSidebar();
              }
            )
          );
        });
      }

      const ignoredItems = (data.items || []).filter((it) => it.status === "ignored");
      ignoredBlock.classList.toggle("hidden", ignoredItems.length === 0);
      ignoredItems.forEach((it) => {
        ignoredChipsContainer.appendChild(
          buildConfirmCard(
            it.symptom_name || it.symptom_id,
            `Bỏ qua (${it.reason || "quá khứ"})`,
            "is-ignored",
            "clock",
            "is-ignored",
            null,
            null
          )
        );
      });

      const suggestedItems = (data.items || []).filter(
        (it) => it.status === "suggested" && !(it.symptom_id in pendingConfirmed)
      );
      suggestedCard.classList.toggle("hidden", suggestedItems.length === 0);
      suggestedItems.forEach((it) => {
        suggestedChipsContainer.appendChild(
          buildConfirmCard(
            it.symptom_name || it.symptom_id,
            `Gợi ý từ "${it.matched_phrase}"`,
            "is-suggested",
            "help-circle",
            "",
            "Thêm",
            () => {
              pendingConfirmed[it.symptom_id] = 1.0;
              expandConfirmedImplies(it.symptom_id, 1.0);
              drawChips();
              renderSidebar();
            }
          )
        );
      });

      const unrec = data.unrecognized_phrases || [];
      unrecognizedAccordionWrap.classList.toggle("hidden", unrec.length === 0);
      if (unrec.length > 0) {
        unrecognizedText.textContent = unrec.join(", ");
      }
      if (oosNoticeStep2 && data.out_of_scope_notice) {
        oosNoticeStep2.classList.toggle("hidden", confirmedEntries.length > 0);
      }
      renderStep2AddChips();
    };

    step2RedrawFn = drawChips;
    drawChips();
    setActiveStep(2);
  }

  function createMatchRingSvg(cfPercent, isTop) {
    const size = isTop ? 96 : 64;
    const center = size / 2;
    const radius = isTop ? 41 : 26;
    const circumference = 2 * Math.PI * radius;
    const pct = Math.max(0, Math.min(100, cfPercent));
    const offset = circumference * (1 - pct / 100);
    const color =
      pct >= 75
        ? "var(--match-high)"
        : pct >= 50
          ? "var(--match-mid)"
          : "var(--match-low)";
    const levelLabel = pct >= 75 ? "cao" : pct >= 50 ? "trung bình" : "thấp";

    const wrap = createEl("div", null, "match-ring-wrap");
    const svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("class", "ring-svg");
    svg.setAttribute("viewBox", `0 0 ${size} ${size}`);
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", `Độ phù hợp ${pct} phần trăm, mức ${levelLabel}`);

    const bg = document.createElementNS(SVG_NS, "circle");
    bg.setAttribute("class", "ring-bg");
    bg.setAttribute("cx", String(center));
    bg.setAttribute("cy", String(center));
    bg.setAttribute("r", String(radius));

    const fg = document.createElementNS(SVG_NS, "circle");
    fg.setAttribute("class", "ring-fg");
    fg.setAttribute("cx", String(center));
    fg.setAttribute("cy", String(center));
    fg.setAttribute("r", String(radius));
    fg.setAttribute("stroke", color);
    fg.setAttribute("stroke-dasharray", String(circumference));
    fg.setAttribute("stroke-dashoffset", String(offset));

    const txt = document.createElementNS(SVG_NS, "text");
    txt.setAttribute("class", "ring-text");
    txt.setAttribute("x", String(center));
    txt.setAttribute("y", String(isTop ? center + 10 : center + 7));
    txt.setAttribute("text-anchor", "middle");
    txt.textContent = `${pct}%`;

    svg.appendChild(bg);
    svg.appendChild(fg);
    svg.appendChild(txt);
    wrap.appendChild(svg);

    const lbl = createEl("div", null);
    lbl.appendChild(createEl("div", `Phù hợp: ${levelLabel}`, "caption"));
    wrap.appendChild(lbl);
    return wrap;
  }

  function createAlertListBox(title, items, boxClass, iconId, collapsible = false) {
    if (!items || items.length === 0) return null;
    if (collapsible) {
      const details = document.createElement("details");
      details.className = "alert-box alert-neutral";
      const summary = createEl("summary", null, "alert-title");
      summary.style.cursor = "pointer";
      summary.appendChild(createSpriteIcon(iconId));
      summary.appendChild(createEl("span", title));
      details.appendChild(summary);
      const ul = createEl("ul", null, "alert-list");
      items.forEach((line) => ul.appendChild(createEl("li", line)));
      details.appendChild(ul);
      return details;
    }

    const box = createEl("div", null, `alert-box ${boxClass}`);
    const titleEl = createEl("div", null, "alert-title");
    titleEl.appendChild(createSpriteIcon(iconId));
    titleEl.appendChild(createEl("span", title));
    box.appendChild(titleEl);
    const ul = createEl("ul", null, "alert-list");
    items.forEach((line) => ul.appendChild(createEl("li", line)));
    box.appendChild(ul);
    return box;
  }

  function buildDiseaseCard(exp, idx) {
    const isTop = idx === 0;
    const card = createEl("article", null, "card disease-card" + (isTop ? " is-top" : ""));

    const rank = createEl("div", null, "rank-tag");
    rank.appendChild(createSpriteIcon("stethoscope"));
    rank.appendChild(createEl("span", `Gợi ý #${idx + 1}`));
    card.appendChild(rank);

    const topRow = createEl("div", null, "disease-top-row");
    const nameBlock = createEl("div", null);
    nameBlock.appendChild(createEl("h3", exp.disease_name, "disease-title"));
    nameBlock.appendChild(createEl("p", `Khoa nên khám: ${exp.department}`, "caption"));
    if (exp.unverified_label) {
      const b = createEl("span", null, "badge badge-draft");
      b.style.marginTop = "6px";
      b.appendChild(createSpriteIcon("info"));
      b.appendChild(createEl("span", exp.unverified_label));
      nameBlock.appendChild(b);
    }
    topRow.appendChild(nameBlock);
    topRow.appendChild(createMatchRingSvg(exp.cf_percent, isTop));
    card.appendChild(topRow);

    const summaryP = createEl("p", exp.summary_text);
    summaryP.style.marginTop = "12px";
    card.appendChild(summaryP);

    if (isTop) {
      const careBox = createAlertListBox(
        "Hướng dẫn chăm sóc tham khảo",
        exp.care_advice,
        "alert-info",
        "heart-pulse",
        false
      );
      if (careBox) card.appendChild(careBox);

      const urgentBox = createAlertListBox(
        "Nên đi khám sớm nếu:",
        exp.danger_signs_urgent,
        "alert-amber",
        "clock",
        false
      );
      const watch115Box = createAlertListBox(
        "Gọi 115 nếu xuất hiện:",
        exp.danger_signs_emergency,
        "alert-neutral",
        "info",
        true
      );
      if (urgentBox || watch115Box) {
        const split = createEl("div", null, "alerts-split");
        if (urgentBox) split.appendChild(urgentBox);
        if (watch115Box) split.appendChild(watch115Box);
        card.appendChild(split);
      }

      const riskBox = createAlertListBox(
        "Nhóm cần thận trọng hơn",
        exp.risk_groups,
        "alert-neutral",
        "shield",
        true
      );
      if (riskBox) card.appendChild(riskBox);
    }

    if (exp.steps && exp.steps.length > 0) {
      const acc = createEl("div", null, "accordion");
      const panelId = `why-panel-${idx}`;
      const trigger = createEl("button", null, "accordion-trigger");
      trigger.type = "button";
      trigger.setAttribute("aria-expanded", "false");
      trigger.setAttribute("aria-controls", panelId);
      trigger.appendChild(createEl("span", isTop ? "Vì sao hệ thống gợi ý?" : "Chi tiết & lưu ý bệnh này"));
      trigger.appendChild(createSpriteIcon("chevron-down", "icon accordion-chevron"));

      const panel = createEl("div", null, "accordion-panel hidden");
      panel.id = panelId;

      if (!isTop) {
        const careBox = createAlertListBox(
          "Hướng dẫn chăm sóc",
          exp.care_advice,
          "alert-info",
          "heart-pulse",
          false
        );
        if (careBox) panel.appendChild(careBox);
        const urgentBox = createAlertListBox(
          "Nên đi khám sớm nếu:",
          exp.danger_signs_urgent,
          "alert-amber",
          "clock",
          false
        );
        if (urgentBox) panel.appendChild(urgentBox);
        const watchBox = createAlertListBox(
          "Gọi 115 nếu xuất hiện:",
          exp.danger_signs_emergency,
          "alert-neutral",
          "info",
          false
        );
        if (watchBox) panel.appendChild(watchBox);
      }

      const ul = createEl("ul", null, "alert-list");
      exp.steps.forEach((step) => {
        const li = createEl("li", null);
        li.appendChild(createEl("span", step.summary));
        const roleClass =
          step.role === "core"
            ? "badge badge-core"
            : step.role === "negative"
              ? "badge badge-negative"
              : "badge badge-support";
        const b = createEl("span", step.role_label, roleClass);
        b.style.marginLeft = "8px";
        li.appendChild(b);
        if (step.source) {
          li.appendChild(
            createEl("div", `Nguồn: ${step.source.title} (${step.source.url})`, "caption")
          );
        }
        ul.appendChild(li);
      });
      panel.appendChild(ul);

      trigger.addEventListener("click", () => {
        const isOpen = trigger.getAttribute("aria-expanded") === "true";
        trigger.setAttribute("aria-expanded", String(!isOpen));
        panel.classList.toggle("hidden", isOpen);
      });
      acc.appendChild(trigger);
      acc.appendChild(panel);
      card.appendChild(acc);
    }

    return card;
  }

  function renderStep4Results(data) {
    latestResultData = data;
    clearChildren(diseasesContainer);
    renderRedFlags(data.red_flags || []);

    const hasRedFlags = (data.red_flags || []).length > 0;
    priorityEmergencyNote.classList.toggle("hidden", !hasRedFlags);

    clearChildren(thirdPersonStep4);
    if (data.third_person_notice) {
      const row = createEl("div", null, "alert-title");
      row.style.fontWeight = "500";
      row.style.fontSize = "15px";
      row.appendChild(createSpriteIcon("info"));
      row.appendChild(createEl("span", data.third_person_notice));
      thirdPersonStep4.appendChild(row);
      thirdPersonStep4.classList.remove("hidden");
    } else {
      thirdPersonStep4.classList.add("hidden");
    }

    unverifiedBadge.classList.toggle("hidden", !data.uses_unverified_rules);

    if (data.insufficient_evidence || !data.explanation || data.explanation.length === 0) {
      insufficientText.textContent =
        data.out_of_scope_notice ||
        data.vague_notice ||
        "Hiện chưa đủ thông tin để gợi ý bệnh cụ thể. Bạn nên đến cơ sở y tế để được khám.";
      insufficientCard.classList.remove("hidden");
      setActiveStep(4);
      return;
    }

    insufficientCard.classList.add("hidden");
    const list = data.explanation;
    diseasesContainer.appendChild(buildDiseaseCard(list[0], 0));

    if (list.length > 1) {
      const restGrid = createEl("div", null, "diseases-rest-grid");
      list.slice(1).forEach((exp, i) => {
        restGrid.appendChild(buildDiseaseCard(exp, i + 1));
      });
      diseasesContainer.appendChild(restGrid);
    }

    setActiveStep(4);
  }

  function renderDiagnosisResponse(data) {
    currentSessionId = data.session_id;
    renderRedFlags(data.red_flags || []);

    if (data.next_question && !data.should_stop) {
      currentQuestionSymptomId = data.next_question.symptom_id;
      const num = (data.asked_count || 0) + 1;
      questionStepLabel.textContent = `CÂU ${num}/10`;
      miniProgressFill.style.width = `${Math.min(100, num * 10)}%`;
      questionText.textContent = data.next_question.question;
      setActiveStep(3);
      return;
    }

    currentQuestionSymptomId = null;
    renderStep4Results(data);
  }

  async function handleStep1Continue() {
    showError("");
    const text = symptomTextEl.value.trim();
    if (!text && selectedIds.size === 0) {
      showError("Vui lòng nhập mô tả hoặc chọn ít nhất 1 triệu chứng trước khi tiếp tục.");
      return;
    }
    setLoading(true);
    try {
      const resp = await fetch("/api/extract", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          text,
          selected_symptoms: Array.from(selectedIds),
        }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        showError(translateServerError(data.detail, "Không thể phân tích triệu chứng. Vui lòng thử lại."));
        return;
      }
      renderStep2Confirmation(data);
    } catch (_err) {
      showError("Không kết nối được tới máy chủ. Vui lòng thử lại sau ít phút.");
    } finally {
      setLoading(false);
    }
  }

  async function handleStep2Confirm() {
    showError("");
    latestResultData = null;
    setLoading(true);
    try {
      const resp = await fetch("/api/diagnose", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          text: symptomTextEl.value.trim(),
          confirmed_symptoms: pendingConfirmed,
        }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        showError(translateServerError(data.detail, "Không thể bắt đầu suy diễn. Vui lòng thử lại."));
        return;
      }
      renderDiagnosisResponse(data);
    } catch (_err) {
      showError("Không kết nối được tới máy chủ. Vui lòng thử lại.");
    } finally {
      setLoading(false);
    }
  }

  async function sendAnswer(answer, finish = false) {
    if (!currentSessionId) return;
    showError("");
    const askedSymId = currentQuestionSymptomId;
    setLoading(true);
    try {
      const payload = finish
        ? { finish: true }
        : { symptom_id: askedSymId, answer, finish: false };
      const resp = await fetch(
        `/api/session/${encodeURIComponent(currentSessionId)}/answer`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        }
      );
      const data = await resp.json();
      if (!resp.ok) {
        showError(
          translateServerError(
            data.detail,
            "Phiên hỏi đáp đã hết hạn. Vui lòng quay lại để bắt đầu lại."
          )
        );
        return;
      }
      if (!finish && askedSymId) {
        if (answer === "yes") pendingConfirmed[askedSymId] = 1.0;
        else if (answer === "no") pendingConfirmed[askedSymId] = -1.0;
      }
      renderDiagnosisResponse(data);
    } catch (_err) {
      showError("Mất kết nối tới máy chủ. Vui lòng thử bấm lại câu trả lời.");
    } finally {
      setLoading(false);
    }
  }

  function resetAll() {
    symptomTextEl.value = "";
    symptomSearchEl.value = "";
    activeGroupFilter = "all";
    step2ActiveGroupFilter = "all";
    if (step2SymptomSearchEl) {
      step2SymptomSearchEl.value = "";
    }
    expandedGroups.clear();
    searchExpanded = false;
    selectedIds.clear();
    pendingConfirmed = {};
    step2RedrawFn = null;
    currentSessionId = null;
    currentQuestionSymptomId = null;
    latestResultData = null;
    renderGroupTabs();
    renderSelectedTray();
    renderSymptomPicker();
    renderRedFlags([]);
    showError("");
    updateStep1Controls();
    setActiveStep(1);
  }

  stepTriggers.forEach((btn, idx) => {
    if (!btn) return;
    btn.addEventListener("click", () => {
      const targetStep = idx + 1;
      if (targetStep < activeStep) {
        setActiveStep(targetStep);
      }
    });
  });

  if (btnHowItWorks && howItWorksDialog) {
    btnHowItWorks.addEventListener("click", () => {
      if (typeof howItWorksDialog.showModal === "function") {
        howItWorksDialog.showModal();
      } else {
        howItWorksDialog.setAttribute("open", "");
      }
    });
    btnCloseHowDialog.addEventListener("click", () => {
      if (typeof howItWorksDialog.close === "function") {
        howItWorksDialog.close();
      } else {
        howItWorksDialog.removeAttribute("open");
      }
    });
    howItWorksDialog.addEventListener("click", (e) => {
      if (e.target === howItWorksDialog && typeof howItWorksDialog.close === "function") {
        howItWorksDialog.close();
      }
    });
  }

  document.addEventListener("keydown", (e) => {
    if (activeStep !== 3 || isLoadingRequest || !currentQuestionSymptomId) return;
    if (e.altKey || e.ctrlKey || e.metaKey) return;
    const tag = (e.target && e.target.tagName) || "";
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || e.target?.isContentEditable) {
      return;
    }
    if (e.key === "1") {
      e.preventDefault();
      sendAnswer("yes");
    } else if (e.key === "2") {
      e.preventDefault();
      sendAnswer("no");
    } else if (e.key === "3") {
      e.preventDefault();
      sendAnswer("unknown");
    }
  });

  symptomTextEl.addEventListener("input", updateStep1Controls);
  symptomSearchEl.addEventListener("input", () => {
    searchExpanded = false;
    renderSymptomPicker();
  });
  if (step2SymptomSearchEl) {
    step2SymptomSearchEl.addEventListener("input", renderStep2AddChips);
  }

  document.querySelectorAll(".sample-pill").forEach((btn) => {
    btn.addEventListener("click", () => {
      symptomTextEl.value = btn.getAttribute("data-sample") || "";
      updateStep1Controls();
      symptomTextEl.focus();
    });
  });

  btnToggleUnrecognized.addEventListener("click", () => {
    const isOpen = btnToggleUnrecognized.getAttribute("aria-expanded") === "true";
    btnToggleUnrecognized.setAttribute("aria-expanded", String(!isOpen));
    unrecognizedPanel.classList.toggle("hidden", isOpen);
  });

  btnCloseError.addEventListener("click", () => showError(""));
  btnContinue.addEventListener("click", handleStep1Continue);
  btnBackToStep1.addEventListener("click", () => setActiveStep(1));
  btnConfirmProceed.addEventListener("click", handleStep2Confirm);
  btnYes.addEventListener("click", () => sendAnswer("yes"));
  btnNo.addEventListener("click", () => sendAnswer("no"));
  btnUnknown.addEventListener("click", () => sendAnswer("unknown"));
  btnBackToStep2.addEventListener("click", () => setActiveStep(2));
  btnFinish.addEventListener("click", () => sendAnswer(null, true));
  btnPrint.addEventListener("click", () => window.print());
  btnStartOver.addEventListener("click", resetAll);

  updateStep1Controls();
  renderSidebar();
  loadInitialCatalog();
})();
