(() => {
  const MAX_SELECTED_SYMPTOMS = 50;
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
  let selectedIds = new Set();
  let pendingConfirmed = {};
  let currentSessionId = null;
  let currentQuestionSymptomId = null;
  let activeStep = 1;
  let maxReachedStep = 1;
  let isLoadingRequest = false;
  let answeredHistory = [];
  let latestResultData = null;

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
      return "Phiên làm việc đã hết hạn hoặc không tồn tại. Vui lòng quay lại bước mô tả triệu chứng để bắt đầu phiên mới.";
    }
    if (lower.includes("failed to fetch") || lower.includes("network")) {
      return "Không kết nối được tới máy chủ. Vui lòng kiểm tra xem máy chủ đã chạy chưa và thử lại.";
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

  function getSymptomName(symId) {
    const found = allSymptoms.find((s) => s.id === symId);
    return found ? found.name : symId;
  }

  function makeSidebarCard(titleText, iconId) {
    const card = createEl("section", null, "sidebar-card");
    const head = createEl("div", null, "sidebar-row");
    head.style.marginBottom = "10px";
    head.style.fontWeight = "700";
    head.style.fontSize = "15px";
    head.appendChild(createSpriteIcon(iconId));
    head.appendChild(createEl("span", titleText));
    card.appendChild(head);
    return card;
  }

  function renderSidebar() {
    if (!sidebarContent) return;
    clearChildren(sidebarContent);

    if (activeStep === 1) {
      const howCard = makeSidebarCard("Cách hệ thống hoạt động", "book-open");
      const ulHow = createEl("ul", null, "sidebar-list");
      [
        ["stethoscope", "1. Bạn mô tả triệu chứng tự nhiên hoặc chọn từ danh sách."],
        ["help-circle", "2. Hệ thống hiểu ý, cho bạn kiểm tra lại và hỏi thêm nếu cần."],
        ["heart-pulse", "3. Đưa ra gợi ý tham khảo kèm hướng chăm sóc an toàn."],
      ].forEach(([ico, txt]) => {
        const li = createEl("li", null, "sidebar-row");
        li.appendChild(createSpriteIcon(ico));
        li.appendChild(createEl("span", txt));
        ulHow.appendChild(li);
      });
      howCard.appendChild(ulHow);
      sidebarContent.appendChild(howCard);

      const tipsCard = makeSidebarCard("Mẹo mô tả tốt", "info");
      const ulTips = createEl("ul", null, "sidebar-list");
      [
        "Nói rõ triệu chứng bắt đầu từ khi nào (hôm nay hay vài ngày).",
        "Cho biết có sốt hay không và khoảng bao nhiêu độ.",
        "Nêu rõ vị trí đau hoặc khó chịu (ngực, bụng, đầu, họng...).",
      ].forEach((tip) => {
        const li = createEl("li", null, "sidebar-row");
        li.appendChild(createSpriteIcon("check"));
        li.appendChild(createEl("span", tip));
        ulTips.appendChild(li);
      });
      tipsCard.appendChild(ulTips);
      sidebarContent.appendChild(tipsCard);

      const privCard = makeSidebarCard("Quyền riêng tư", "shield");
      privCard.appendChild(
        createEl(
          "p",
          "Nội dung bạn nhập chỉ giữ tạm trong bộ nhớ phiên hiện tại và không lưu trữ thành hồ sơ cá nhân.",
          "caption"
        )
      );
      sidebarContent.appendChild(privCard);
      return;
    }

    // Bước 2 - 4: Tóm tắt phiên trực tiếp từ trạng thái trang (không gọi thêm API)
    const symCard = makeSidebarCard("Triệu chứng đã hiểu", "check");
    const entries = Object.entries(pendingConfirmed || {});
    if (entries.length === 0) {
      symCard.appendChild(
        createEl("p", "Chưa có triệu chứng nào được xác nhận.", "caption")
      );
    } else {
      const pills = createEl("div", null, "sidebar-chips");
      entries.forEach(([sid, cfVal]) => {
        const isNeg = cfVal < 0;
        const isUncert = cfVal > 0 && cfVal < 1;
        const cls = isNeg
          ? "sidebar-pill is-negative"
          : isUncert
          ? "sidebar-pill is-uncertain"
          : "sidebar-pill";
        const suffix = isNeg ? " (Không)" : isUncert ? " (50%)" : "";
        pills.appendChild(createEl("span", `${getSymptomName(sid)}${suffix}`, cls));
      });
      symCard.appendChild(pills);
    }
    sidebarContent.appendChild(symCard);

    const ansCard = makeSidebarCard(`Đã trả lời: ${answeredHistory.length} câu`, "help-circle");
    if (answeredHistory.length === 0) {
      ansCard.appendChild(
        createEl("p", "Chưa có câu trả lời làm rõ nào.", "caption")
      );
    } else {
      const ulAns = createEl("ul", null, "sidebar-list");
      answeredHistory.forEach((item) => {
        const li = createEl("li", null, "sidebar-row");
        const label =
          item.answer === "yes"
            ? "Có"
            : item.answer === "no"
            ? "Không"
            : "Không rõ";
        li.appendChild(createSpriteIcon(item.answer === "yes" ? "check" : item.answer === "no" ? "x" : "help-circle"));
        li.appendChild(createEl("span", `${getSymptomName(item.symptom_id)}: ${label}`));
        ulAns.appendChild(li);
      });
      ansCard.appendChild(ulAns);
    }
    sidebarContent.appendChild(ansCard);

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
        "Sốt cao kéo dài, khó thở, đau ngực hoặc lú lẫn bất thường."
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

    if (activeStep === 4) {
      const riskItems = [];
      if (latestResultData && Array.isArray(latestResultData.explanation)) {
        latestResultData.explanation.forEach((exp) => {
          (exp.risk_groups || []).forEach((rg) => {
            if (!riskItems.includes(rg)) riskItems.push(rg);
          });
        });
      }
      const riskCard = makeSidebarCard("Nhóm cần thận trọng hơn", "shield");
      if (riskItems.length === 0) {
        riskCard.appendChild(
          createEl(
            "p",
            "Trẻ nhỏ, người cao tuổi, phụ nữ mang thai hoặc người có bệnh nền nên đi khám sớm.",
            "caption"
          )
        );
      } else {
        const ulRisk = createEl("ul", null, "sidebar-list");
        riskItems.slice(0, 4).forEach((rg) => {
          const li = createEl("li", null, "sidebar-row");
          li.appendChild(createSpriteIcon("info"));
          li.appendChild(createEl("span", rg));
          ulRisk.appendChild(li);
        });
        riskCard.appendChild(ulRisk);
      }
      const neutralCall = createEl("a", null, "btn btn-outline");
      neutralCall.href = "tel:115";
      neutralCall.style.width = "100%";
      neutralCall.style.marginTop = "12px";
      neutralCall.appendChild(createSpriteIcon("phone"));
      neutralCall.appendChild(createEl("span", "Đường dây cấp cứu 115"));
      riskCard.appendChild(neutralCall);
      sidebarContent.appendChild(riskCard);
    }
  }

  function setActiveStep(stepNumber) {
    activeStep = stepNumber;
    if (stepNumber > maxReachedStep) {
      maxReachedStep = stepNumber;
    }

    const stepNames = [
      "Mô tả triệu chứng",
      "Xác nhận triệu chứng",
      "Hỏi đáp làm rõ",
      "Kết quả tham khảo",
    ];
    mobileStepLabel.textContent = `Bước ${stepNumber}/4: ${stepNames[stepNumber - 1]}`;
    mobileStepCount.textContent = `${stepNumber}/4`;
    heroCard.classList.toggle("is-compact", stepNumber > 1);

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

  function renderGroupTabs() {
    clearChildren(groupTabsEl);
    const tabs = [{ id: "all", label: "Tất cả" }].concat(
      allGroups.map((g) => ({
        id: g.group_id,
        label: g.group_name.replace("Nhóm bệnh ", ""),
      }))
    );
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
      btn.appendChild(createEl("span", tab.label));
      btn.addEventListener("click", () => {
        activeGroupFilter = tab.id;
        renderGroupTabs();
        renderSymptomPicker();
      });
      groupTabsEl.appendChild(btn);
    });
  }

  function renderSymptomPicker() {
    clearChildren(symptomPickerEl);
    const q = symptomSearchEl.value.trim().toLowerCase();
    const symGroups = buildSymptomGroupLookup();

    const filtered = allSymptoms.filter((s) => {
      const matchesText =
        !q || s.name.toLowerCase().includes(q) || s.id.toLowerCase().includes(q);
      const matchesGroup =
        activeGroupFilter === "all" ||
        (symGroups[s.id] && symGroups[s.id].has(activeGroupFilter));
      return matchesText && matchesGroup;
    });

    if (filtered.length === 0) {
      symptomPickerEl.appendChild(
        createEl("p", "Không tìm thấy triệu chứng khớp từ khóa. Bạn có thể mô tả trực tiếp ở ô phía trên.", "caption")
      );
      return;
    }

    const grid = createEl("div", null, "chips-grid");
    grid.style.marginTop = "0";
    filtered.forEach((sym) => {
      const isSelected = selectedIds.has(sym.id);
      const chip = createEl("button", null, "chip" + (isSelected ? " is-selected" : ""));
      chip.type = "button";
      chip.setAttribute("aria-pressed", String(isSelected));
      if (isSelected) {
        chip.appendChild(createSpriteIcon("check"));
      }
      chip.appendChild(createEl("span", sym.name));
      chip.addEventListener("click", () => {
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
        renderSymptomPicker();
        updateStep1Controls();
      });
      grid.appendChild(chip);
    });
    symptomPickerEl.appendChild(grid);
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
      renderSymptomPicker();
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

  function renderStep2Confirmation(data) {
    pendingConfirmed = { ...(data.confirmed_symptoms || {}) };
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
            "Chưa ghi nhận triệu chứng chắc chắn nào. Bạn có thể bấm Quay lại chỉnh sửa để mô tả rõ hơn hoặc chọn gợi ý bên dưới.",
            "caption"
          )
        );
      } else {
        confirmedEntries.forEach(([symId, cfVal]) => {
          const isNeg = cfVal < 0;
          const isUncert = cfVal > 0 && cfVal < 1;
          const chip = createEl(
            "div",
            null,
            "chip-status" + (isUncert ? " is-uncertain" : "")
          );
          const leftPart = createEl("div", null, "chip-status-main");
          leftPart.appendChild(
            createSpriteIcon(isNeg ? "x" : isUncert ? "clock" : "check")
          );
          const statusText = isNeg
            ? "Không có"
            : isUncert
            ? "Không chắc (50%)"
            : "Có";
          leftPart.appendChild(
            createEl("span", `${getSymptomName(symId)} — ${statusText}`)
          );
          chip.appendChild(leftPart);

          const btnRemove = createEl("button", null, "chip-mini-btn");
          btnRemove.type = "button";
          btnRemove.appendChild(createSpriteIcon("x"));
          btnRemove.appendChild(createEl("span", "Bỏ"));
          btnRemove.addEventListener("click", () => {
            delete pendingConfirmed[symId];
            drawChips();
            renderSidebar();
          });
          chip.appendChild(btnRemove);
          confirmChipsContainer.appendChild(chip);
        });
      }

      const ignoredItems = (data.items || []).filter((it) => it.status === "ignored");
      ignoredBlock.classList.toggle("hidden", ignoredItems.length === 0);
      ignoredItems.forEach((it) => {
        const chip = createEl("div", null, "chip-status is-ignored");
        const leftPart = createEl("div", null, "chip-status-main");
        leftPart.appendChild(createSpriteIcon("clock"));
        leftPart.appendChild(
          createEl("span", `${it.symptom_name || it.symptom_id} (${it.reason || "bỏ qua"})`)
        );
        chip.appendChild(leftPart);
        ignoredChipsContainer.appendChild(chip);
      });

      const suggestedItems = (data.items || []).filter(
        (it) => it.status === "suggested" && !(it.symptom_id in pendingConfirmed)
      );
      suggestedCard.classList.toggle("hidden", suggestedItems.length === 0);
      suggestedItems.forEach((it) => {
        const chip = createEl("div", null, "chip-status is-suggested");
        const leftPart = createEl("div", null, "chip-status-main");
        leftPart.appendChild(createSpriteIcon("help-circle"));
        leftPart.appendChild(
          createEl("span", `"${it.matched_phrase}" gần giống ${it.symptom_name || it.symptom_id}`)
        );
        chip.appendChild(leftPart);

        const btnAccept = createEl("button", null, "chip-mini-btn");
        btnAccept.type = "button";
        btnAccept.appendChild(createSpriteIcon("check"));
        btnAccept.appendChild(createEl("span", "Xác nhận"));
        btnAccept.addEventListener("click", () => {
          pendingConfirmed[it.symptom_id] = 1.0;
          drawChips();
          renderSidebar();
        });
        chip.appendChild(btnAccept);
        suggestedChipsContainer.appendChild(chip);
      });

      const unrec = data.unrecognized_phrases || [];
      unrecognizedAccordionWrap.classList.toggle("hidden", unrec.length === 0);
      if (unrec.length > 0) {
        unrecognizedText.textContent = unrec.join(", ");
      }
    };

    drawChips();
    setActiveStep(2);
  }

  function createMatchRingSvg(cfPercent) {
    const radius = 28;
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
    svg.setAttribute("viewBox", "0 0 72 72");
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", `Độ phù hợp ${pct} phần trăm, mức ${levelLabel}`);

    const bg = document.createElementNS(SVG_NS, "circle");
    bg.setAttribute("class", "ring-bg");
    bg.setAttribute("cx", "36");
    bg.setAttribute("cy", "36");
    bg.setAttribute("r", String(radius));

    const fg = document.createElementNS(SVG_NS, "circle");
    fg.setAttribute("class", "ring-fg");
    fg.setAttribute("cx", "36");
    fg.setAttribute("cy", "36");
    fg.setAttribute("r", String(radius));
    fg.setAttribute("stroke", color);
    fg.setAttribute("stroke-dasharray", String(circumference));
    fg.setAttribute("stroke-dashoffset", String(offset));

    const txt = document.createElementNS(SVG_NS, "text");
    txt.setAttribute("class", "ring-text");
    txt.setAttribute("x", "36");
    txt.setAttribute("y", "42");
    txt.setAttribute("text-anchor", "middle");
    txt.textContent = `${pct}%`;

    svg.appendChild(bg);
    svg.appendChild(fg);
    svg.appendChild(txt);
    wrap.appendChild(svg);

    const lbl = createEl("div", null);
    lbl.appendChild(createEl("div", `Mức phù hợp: ${levelLabel}`, "caption"));
    wrap.appendChild(lbl);
    return wrap;
  }

  function createAlertListBox(title, items, boxClass, iconId, collapsible = false, defaultOpen = false) {
    if (!items || items.length === 0) return null;
    if (collapsible) {
      const details = document.createElement("details");
      details.className = "alert-box alert-neutral";
      if (defaultOpen) details.open = true;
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
    const card = createEl("article", null, "card disease-card" + (idx === 0 ? " is-top" : ""));

    const rank = createEl("div", null, "rank-tag");
    rank.appendChild(createSpriteIcon("stethoscope"));
    rank.appendChild(createEl("span", `Gợi ý #${idx + 1}`));
    card.appendChild(rank);

    const topRow = createEl("div", null, "disease-top-row");
    const nameBlock = createEl("div", null);
    nameBlock.appendChild(createEl("h3", exp.disease_name));
    nameBlock.appendChild(createEl("p", `Khoa nên khám: ${exp.department}`, "caption"));
    if (exp.unverified_label) {
      const b = createEl("span", null, "badge badge-draft");
      b.style.marginTop = "6px";
      b.appendChild(createSpriteIcon("info"));
      b.appendChild(createEl("span", exp.unverified_label));
      nameBlock.appendChild(b);
    }
    topRow.appendChild(nameBlock);
    topRow.appendChild(createMatchRingSvg(exp.cf_percent));
    card.appendChild(topRow);

    const summaryP = createEl("p", exp.summary_text);
    summaryP.style.marginTop = "12px";
    card.appendChild(summaryP);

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
      true,
      idx === 0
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
      true,
      false
    );
    if (riskBox) card.appendChild(riskBox);

    if (exp.steps && exp.steps.length > 0) {
      const acc = createEl("div", null, "accordion");
      const panelId = `why-panel-${idx}`;
      const trigger = createEl("button", null, "accordion-trigger");
      trigger.type = "button";
      trigger.setAttribute("aria-expanded", "false");
      trigger.setAttribute("aria-controls", panelId);
      trigger.appendChild(createEl("span", "Vì sao hệ thống gợi ý?"));
      trigger.appendChild(createSpriteIcon("chevron-down", "icon accordion-chevron"));

      const panel = createEl("div", null, "accordion-panel hidden");
      panel.id = panelId;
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
      questionStepLabel.textContent = `Câu ${num}/10`;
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
    answeredHistory = [];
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
    const askedQ = questionText.textContent;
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
        answeredHistory.push({
          symptom_id: askedSymId,
          question: askedQ,
          answer,
        });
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
    selectedIds.clear();
    pendingConfirmed = {};
    currentSessionId = null;
    currentQuestionSymptomId = null;
    answeredHistory = [];
    latestResultData = null;
    maxReachedStep = 1;
    renderGroupTabs();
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

  // Phím tắt ở Bước 3: 1 = Có, 2 = Không, 3 = Không rõ (Enter giữ mặc định trên nút focus)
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
  symptomSearchEl.addEventListener("input", renderSymptomPicker);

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
