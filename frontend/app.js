(() => {
  const MAX_SELECTED_SYMPTOMS = 50;
  const SVG_NS = "http://www.w3.org/2000/svg";

  let allSymptoms = [];
  let allGroups = [];
  let activeGroupFilter = "all";
  let selectedIds = new Set();

  // Trạng thái bước 2 (xác nhận)
  let pendingConfirmed = {}; // {symptom_id: cf}
  let lastExtractResponse = null;

  // Trạng thái bước 3 (hỏi đáp)
  let currentSessionId = null;
  let currentQuestionSymptomId = null;

  const stepPills = [
    document.getElementById("stepPill1"),
    document.getElementById("stepPill2"),
    document.getElementById("stepPill3"),
    document.getElementById("stepPill4"),
  ];
  const step1Section = document.getElementById("step1Section");
  const step2Section = document.getElementById("step2Section");
  const step3Section = document.getElementById("step3Section");
  const step4Section = document.getElementById("step4Section");

  const symptomTextEl = document.getElementById("symptomText");
  const symptomSearchEl = document.getElementById("symptomSearch");
  const groupTabsEl = document.getElementById("groupTabs");
  const symptomPickerEl = document.getElementById("symptomPicker");
  const btnAnalyze = document.getElementById("btnAnalyze");
  const btnResetStep1 = document.getElementById("btnResetStep1");

  const redFlagSection = document.getElementById("redFlagSection");
  const loadingBanner = document.getElementById("loadingBanner");
  const errorBanner = document.getElementById("errorBanner");

  const confirmChipsContainer = document.getElementById("confirmChipsContainer");
  const thirdPersonStep2 = document.getElementById("thirdPersonStep2");
  const vagueNoticeStep2 = document.getElementById("vagueNoticeStep2");
  const ignoredContainer = document.getElementById("ignoredContainer");
  const suggestedContainer = document.getElementById("suggestedContainer");
  const unrecognizedContainer = document.getElementById("unrecognizedContainer");
  const oosNoticeStep2 = document.getElementById("oosNoticeStep2");
  const btnConfirmProceed = document.getElementById("btnConfirmProceed");
  const btnBackToStep1 = document.getElementById("btnBackToStep1");

  const questionCounter = document.getElementById("questionCounter");
  const questionText = document.getElementById("questionText");
  const btnYes = document.getElementById("btnYes");
  const btnNo = document.getElementById("btnNo");
  const btnUnknown = document.getElementById("btnUnknown");
  const btnFinish = document.getElementById("btnFinish");

  const unverifiedBadge = document.getElementById("unverifiedBadge");
  const priorityEmergencyNote = document.getElementById("priorityEmergencyNote");
  const thirdPersonStep4 = document.getElementById("thirdPersonStep4");
  const insufficientBox = document.getElementById("insufficientBox");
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

  function createSvgIcon(kind) {
    const svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("width", "18");
    svg.setAttribute("height", "18");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("fill", "none");
    svg.setAttribute("stroke", "currentColor");
    svg.setAttribute("stroke-width", "1.8");
    svg.setAttribute("stroke-linecap", "round");
    svg.setAttribute("stroke-linejoin", "round");
    svg.setAttribute("aria-hidden", "true");

    const addPath = (d) => {
      const p = document.createElementNS(SVG_NS, "path");
      p.setAttribute("d", d);
      svg.appendChild(p);
    };
    if (kind === "alert") {
      addPath("M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z");
      addPath("M12 9v4");
      addPath("M12 17h.01");
    } else if (kind === "phone") {
      addPath("M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72c.12.96.36 1.9.7 2.81a2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45c.91.34 1.85.58 2.81.7A2 2 0 0 1 22 16.92z");
    } else if (kind === "clock") {
      addPath("M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20z");
      addPath("M12 6v6l4 2");
    } else if (kind === "check") {
      addPath("M20 6L9 17l-5-5");
    } else {
      addPath("M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20z");
      addPath("M12 16v-4");
      addPath("M12 8h.01");
    }
    return svg;
  }

  function setLoading(isLoading) {
    loadingBanner.classList.toggle("hidden", !isLoading);
    btnAnalyze.disabled = isLoading;
    btnConfirmProceed.disabled = isLoading;
  }

  function showError(msg) {
    if (!msg) {
      errorBanner.textContent = "";
      errorBanner.classList.add("hidden");
      return;
    }
    errorBanner.textContent = msg;
    errorBanner.classList.remove("hidden");
  }

  function setActiveStep(stepNumber) {
    stepPills.forEach((pill, idx) => {
      const n = idx + 1;
      pill.classList.toggle("is-active", n === stepNumber);
      pill.classList.toggle("is-done", n < stepNumber);
    });
    step1Section.classList.toggle("hidden", stepNumber !== 1);
    step2Section.classList.toggle("hidden", stepNumber !== 2);
    step3Section.classList.toggle("hidden", stepNumber !== 3);
    step4Section.classList.toggle("hidden", stepNumber !== 4);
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
      allGroups.map((g) => ({ id: g.group_id, label: g.group_name.replace("Nhóm bệnh ", "") }))
    );
    tabs.forEach((tab) => {
      const btn = createEl("button", tab.label, "tab-btn" + (activeGroupFilter === tab.id ? " is-active" : ""));
      btn.type = "button";
      btn.setAttribute("role", "tab");
      btn.setAttribute("aria-selected", String(activeGroupFilter === tab.id));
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
      symptomPickerEl.appendChild(createEl("p", "Không tìm thấy triệu chứng phù hợp.", "muted"));
      return;
    }

    filtered.forEach((sym) => {
      const label = document.createElement("label");
      label.className = "symptom-item";
      const cb = document.createElement("input");
      cb.type = "checkbox";
      cb.value = sym.id;
      cb.checked = selectedIds.has(sym.id);
      cb.addEventListener("change", () => {
        if (cb.checked) {
          if (selectedIds.size >= MAX_SELECTED_SYMPTOMS) {
            cb.checked = false;
            showError(`Chỉ được chọn tối đa ${MAX_SELECTED_SYMPTOMS} triệu chứng.`);
            return;
          }
          selectedIds.add(sym.id);
        } else {
          selectedIds.delete(sym.id);
        }
        showError("");
      });
      label.appendChild(cb);
      label.appendChild(createEl("span", sym.name));
      symptomPickerEl.appendChild(label);
    });
  }

  async function loadInitialCatalog() {
    try {
      const [rSym, rGrp] = await Promise.all([fetch("/api/symptoms"), fetch("/api/groups")]);
      const dSym = await rSym.json();
      const dGrp = await rGrp.json();
      allSymptoms = dSym.symptoms || [];
      allGroups = dGrp.groups || [];
      renderGroupTabs();
      renderSymptomPicker();
    } catch (_err) {
      showError("Không tải được danh mục triệu chứng từ máy chủ.");
    }
  }

  function renderRedFlags(redFlags) {
    clearChildren(redFlagSection);
    if (!redFlags || redFlags.length === 0) {
      redFlagSection.classList.add("hidden");
      return;
    }
    redFlagSection.classList.remove("hidden");

    const header = createEl("div", null, "red-flag-header");
    const titleWrap = createEl("h2", null, "red-flag-title");
    titleWrap.appendChild(createSvgIcon("alert"));
    titleWrap.appendChild(createEl("span", "CẢNH BÁO CẤP CỨU (RED FLAG)"));
    header.appendChild(titleWrap);

    const callLink = document.createElement("a");
    callLink.href = "tel:115";
    callLink.className = "emergency-call-btn";
    callLink.appendChild(createSvgIcon("phone"));
    callLink.appendChild(createEl("span", "Gọi cấp cứu 115"));
    header.appendChild(callLink);
    redFlagSection.appendChild(header);

    redFlags.forEach((item) => {
      const box = createEl("div", null);
      box.style.marginTop = "8px";
      const nameEl = createEl("strong", item.red_flag.name);
      box.appendChild(nameEl);
      if (item.label) {
        box.appendChild(createEl("span", item.label, "badge badge-draft"));
      }
      box.appendChild(createEl("p", item.red_flag.message));
      box.appendChild(createEl("p", `Khoa khuyến nghị: ${item.red_flag.department}`, "muted"));
      redFlagSection.appendChild(box);
    });
  }

  function getSymptomName(symId) {
    const found = allSymptoms.find((s) => s.id === symId);
    return found ? found.name : symId;
  }

  function renderStep2Confirmation(data) {
    lastExtractResponse = data;
    pendingConfirmed = { ...(data.confirmed_symptoms || {}) };
    renderRedFlags(data.red_flags || []);

    if (data.third_person_notice) {
      thirdPersonStep2.textContent = data.third_person_notice;
      thirdPersonStep2.classList.remove("hidden");
    } else {
      thirdPersonStep2.classList.add("hidden");
    }

    if (data.vague_notice) {
      vagueNoticeStep2.textContent = data.vague_notice;
      vagueNoticeStep2.classList.remove("hidden");
    } else {
      vagueNoticeStep2.classList.add("hidden");
    }

    const drawStep2 = () => {
      clearChildren(confirmChipsContainer);
      clearChildren(ignoredContainer);
      clearChildren(suggestedContainer);
      clearChildren(unrecognizedContainer);

      const confirmedEntries = Object.entries(pendingConfirmed);
      const heading = createEl("p", "Triệu chứng sẽ đưa vào suy diễn:", "field-label");
      confirmChipsContainer.appendChild(heading);

      if (confirmedEntries.length === 0) {
        confirmChipsContainer.appendChild(
          createEl("p", "Chưa có triệu chứng xác nhận nào.", "muted")
        );
      } else {
        const list = createEl("div", null, "chips-list");
        confirmedEntries.forEach(([symId, cfVal]) => {
          const isNeg = cfVal < 0;
          const isUncert = cfVal > 0 && cfVal < 1;
          const cls = isUncert ? "chip chip-uncertain" : "chip chip-certain";
          const chip = createEl("div", null, cls);
          chip.appendChild(createSvgIcon(isUncert ? "clock" : "check"));

          const statusLabel = isNeg
            ? "Không có"
            : isUncert
            ? "Không chắc (50%)"
            : "Chắc chắn";
          chip.appendChild(
            createEl("span", `${getSymptomName(symId)} — ${statusLabel}`)
          );

          const btnRemove = createEl("button", "Bỏ", "chip-action-btn");
          btnRemove.type = "button";
          btnRemove.setAttribute("aria-label", `Bỏ triệu chứng ${getSymptomName(symId)}`);
          btnRemove.addEventListener("click", () => {
            delete pendingConfirmed[symId];
            drawStep2();
          });
          chip.appendChild(btnRemove);
          list.appendChild(chip);
        });
        confirmChipsContainer.appendChild(list);
      }

      const ignoredItems = (data.items || []).filter((it) => it.status === "ignored");
      if (ignoredItems.length > 0) {
        ignoredContainer.appendChild(
          createEl("p", "Đã bỏ qua (quá khứ / giả định):", "field-label")
        );
        const list = createEl("div", null, "chips-list");
        ignoredItems.forEach((it) => {
          const chip = createEl("div", null, "chip chip-ignored");
          chip.appendChild(
            createEl("span", `${it.symptom_name || it.symptom_id} (${it.reason || "bỏ qua"})`)
          );
          list.appendChild(chip);
        });
        ignoredContainer.appendChild(list);
      }

      const suggestedItems = (data.items || []).filter(
        (it) => it.status === "suggested" && !(it.symptom_id in pendingConfirmed)
      );
      if (suggestedItems.length > 0) {
        suggestedContainer.appendChild(
          createEl("p", "Gợi ý gần đúng (chưa tính — bấm để thêm nếu đúng):", "field-label")
        );
        const list = createEl("div", null, "chips-list");
        suggestedItems.forEach((it) => {
          const chip = createEl("div", null, "chip chip-suggested");
          chip.appendChild(
            createEl("span", `"${it.matched_phrase}" -> ${it.symptom_name || it.symptom_id}`)
          );
          const btnAdd = createEl("button", "Xác nhận", "chip-action-btn");
          btnAdd.type = "button";
          btnAdd.addEventListener("click", () => {
            pendingConfirmed[it.symptom_id] = 1.0;
            drawStep2();
          });
          chip.appendChild(btnAdd);
          list.appendChild(chip);
        });
        suggestedContainer.appendChild(list);
      }

      if (data.unrecognized_phrases && data.unrecognized_phrases.length > 0) {
        unrecognizedContainer.appendChild(
          createEl("p", `Cụm hệ thống chưa nhận diện: ${data.unrecognized_phrases.join(", ")}`, "muted")
        );
      }

      if (data.out_of_scope_notice && Object.keys(pendingConfirmed).length === 0) {
        oosNoticeStep2.textContent = data.out_of_scope_notice;
        oosNoticeStep2.classList.remove("hidden");
      } else {
        oosNoticeStep2.classList.add("hidden");
      }
    };

    drawStep2();
    setActiveStep(2);
  }

  function renderDiagnosisState(data) {
    currentSessionId = data.session_id;
    renderRedFlags(data.red_flags || []);

    if (data.next_question && !data.should_stop) {
      currentQuestionSymptomId = data.next_question.symptom_id;
      questionCounter.textContent = `Đã hỏi ${data.asked_count || 0} câu (mỗi câu hỏi 1 triệu chứng)`;
      questionText.textContent = data.next_question.question;
      setActiveStep(3);
      return;
    }

    currentQuestionSymptomId = null;
    renderStep4Results(data);
  }

  function renderListBox(parent, title, items, boxClass, iconKind, with115Link = false) {
    if (!items || items.length === 0) return;
    const box = createEl("div", null, boxClass);
    const titleRow = createEl("div", null);
    titleRow.style.display = "flex";
    titleRow.style.alignItems = "center";
    titleRow.style.justifyContent = "space-between";
    titleRow.style.flexWrap = "wrap";
    titleRow.style.gap = "8px";

    const left = createEl("strong", null);
    left.style.display = "inline-flex";
    left.style.alignItems = "center";
    left.style.gap = "6px";
    left.appendChild(createSvgIcon(iconKind));
    left.appendChild(createEl("span", title));
    titleRow.appendChild(left);

    if (with115Link) {
      const a = document.createElement("a");
      a.href = "tel:115";
      a.className = "emergency-call-btn";
      a.appendChild(createSvgIcon("phone"));
      a.appendChild(createEl("span", "Gọi 115"));
      titleRow.appendChild(a);
    }

    box.appendChild(titleRow);
    const ul = document.createElement("ul");
    ul.style.margin = "8px 0 0 20px";
    items.forEach((line) => ul.appendChild(createEl("li", line)));
    box.appendChild(ul);
    parent.appendChild(box);
  }

  function cfLevelLabel(cfPct) {
    if (cfPct >= 75) return "Mức độ phù hợp: Cao";
    if (cfPct >= 50) return "Mức độ phù hợp: Trung bình";
    return "Mức độ phù hợp: Thấp (tham khảo)";
  }

  function renderCollapsibleWatchBox(parent, title, items) {
    if (!items || items.length === 0) return;
    const details = document.createElement("details");
    details.className = "neutral-watch-box";
    const summary = createEl("summary", null);
    summary.style.cursor = "pointer";
    summary.style.fontWeight = "600";
    summary.style.display = "inline-flex";
    summary.style.alignItems = "center";
    summary.style.gap = "6px";
    summary.appendChild(createSvgIcon("info"));
    summary.appendChild(createEl("span", title));
    details.appendChild(summary);

    const ul = document.createElement("ul");
    ul.style.margin = "8px 0 0 20px";
    items.forEach((line) => ul.appendChild(createEl("li", line)));
    details.appendChild(ul);
    parent.appendChild(details);
  }

  function renderStep4Results(data) {
    clearChildren(diseasesContainer);
    if (data.uses_unverified_rules) {
      unverifiedBadge.textContent = data.unverified_label || "chưa kiểm duyệt";
      unverifiedBadge.classList.remove("hidden");
    } else {
      unverifiedBadge.classList.add("hidden");
    }

    const hasRedFlags = (data.red_flags || []).length > 0;
    priorityEmergencyNote.classList.toggle("hidden", !hasRedFlags);

    if (data.third_person_notice) {
      thirdPersonStep4.textContent = data.third_person_notice;
      thirdPersonStep4.classList.remove("hidden");
    } else {
      thirdPersonStep4.classList.add("hidden");
    }

    if (data.insufficient_evidence || !data.explanation || data.explanation.length === 0) {
      insufficientBox.textContent =
        data.out_of_scope_notice ||
        data.vague_notice ||
        data.message ||
        "Không đủ cơ sở để gợi ý bệnh cụ thể. Vui lòng đến cơ sở y tế để được bác sĩ thăm khám trực tiếp.";
      insufficientBox.classList.remove("hidden");
      setActiveStep(4);
      return;
    }

    insufficientBox.classList.add("hidden");
    data.explanation.forEach((exp) => {
      const card = createEl("article", null, "disease-card");

      const head = createEl("div", null, "disease-head");
      const nameWrap = createEl("div");
      nameWrap.appendChild(createEl("h3", exp.disease_name, ""));
      nameWrap.lastChild.style.margin = "0";
      nameWrap.appendChild(
        createEl("span", `Khoa nên khám: ${exp.department}`, "muted")
      );
      head.appendChild(nameWrap);

      if (exp.unverified_label) {
        head.appendChild(createEl("span", exp.unverified_label, "badge badge-draft"));
      }
      card.appendChild(head);

      const meterRow = createEl("div", null, "cf-meter-row");
      const track = createEl("div", null, "cf-bar-track");
      const fill = createEl("div", null, "cf-bar-fill");
      fill.style.width = `${Math.max(0, Math.min(100, exp.cf_percent))}%`;
      track.appendChild(fill);
      meterRow.appendChild(track);
      meterRow.appendChild(createEl("span", `${exp.cf_percent}%`, "cf-value"));
      card.appendChild(meterRow);
      card.appendChild(createEl("p", cfLevelLabel(exp.cf_percent), "muted"));
      card.appendChild(createEl("p", exp.summary_text));

      renderCollapsibleWatchBox(
        card,
        "Gọi 115 nếu xuất hiện:",
        exp.danger_signs_emergency
      );
      renderListBox(
        card,
        "Nên đi khám sớm nếu:",
        exp.danger_signs_urgent,
        "urgent-box",
        "clock",
        false
      );
      renderListBox(
        card,
        "Nhóm cần thận trọng hơn:",
        exp.risk_groups,
        "risk-group-box",
        "info",
        false
      );
      renderListBox(
        card,
        "Hướng dẫn chăm sóc tham khảo (không thay thế bác sĩ):",
        exp.care_advice,
        "advice-box",
        "info",
        false
      );

      if (exp.steps && exp.steps.length > 0) {
        const details = document.createElement("details");
        details.style.marginTop = "12px";
        const sumEl = createEl("summary", "Vì sao hệ thống gợi ý? (Xem chi tiết luật đã bắn)");
        sumEl.style.cursor = "pointer";
        sumEl.style.fontWeight = "600";
        details.appendChild(sumEl);

        const ul = document.createElement("ul");
        ul.style.marginTop = "8px";
        exp.steps.forEach((step) => {
          const li = document.createElement("li");
          li.style.marginBottom = "6px";
          li.appendChild(createEl("span", step.summary));
          const roleClass =
            step.role === "core"
              ? "badge badge-core"
              : step.role === "negative"
              ? "badge badge-negative"
              : "badge badge-support";
          li.appendChild(createEl("span", step.role_label, roleClass));
          if (step.source) {
            li.appendChild(
              createEl("div", `Nguồn: ${step.source.title} (${step.source.url})`, "muted")
            );
          }
          ul.appendChild(li);
        });
        details.appendChild(ul);
        card.appendChild(details);
      }

      diseasesContainer.appendChild(card);
    });

    setActiveStep(4);
  }

  async function handleStep1Analyze() {
    showError("");
    const text = symptomTextEl.value.trim();
    if (!text && selectedIds.size === 0) {
      showError("Vui lòng nhập mô tả triệu chứng hoặc chọn ít nhất 1 triệu chứng.");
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
        showError(data.detail || "Không thể phân tích mô tả.");
        return;
      }
      renderStep2Confirmation(data);
    } catch (_err) {
      showError("Lỗi kết nối tới máy chủ.");
    } finally {
      setLoading(false);
    }
  }

  async function handleConfirmAndDiagnose() {
    showError("");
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
        showError(data.detail || "Không thể chạy suy diễn.");
        return;
      }
      renderDiagnosisState(data);
    } catch (_err) {
      showError("Lỗi kết nối tới máy chủ.");
    } finally {
      setLoading(false);
    }
  }

  async function sendAnswer(answer, finish = false) {
    if (!currentSessionId) return;
    showError("");
    setLoading(true);
    try {
      const payload = finish
        ? { finish: true }
        : { symptom_id: currentQuestionSymptomId, answer, finish: false };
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
        showError(data.detail || "Phiên hỏi đáp đã hết hạn hoặc không hợp lệ.");
        return;
      }
      renderDiagnosisState(data);
    } catch (_err) {
      showError("Lỗi kết nối tới máy chủ.");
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
    lastExtractResponse = null;
    currentSessionId = null;
    currentQuestionSymptomId = null;
    renderGroupTabs();
    renderSymptomPicker();
    renderRedFlags([]);
    showError("");
    setActiveStep(1);
  }

  symptomSearchEl.addEventListener("input", renderSymptomPicker);
  btnAnalyze.addEventListener("click", handleStep1Analyze);
  btnResetStep1.addEventListener("click", resetAll);
  btnBackToStep1.addEventListener("click", () => setActiveStep(1));
  btnConfirmProceed.addEventListener("click", handleConfirmAndDiagnose);
  btnYes.addEventListener("click", () => sendAnswer("yes"));
  btnNo.addEventListener("click", () => sendAnswer("no"));
  btnUnknown.addEventListener("click", () => sendAnswer("unknown"));
  btnFinish.addEventListener("click", () => sendAnswer(null, true));
  btnPrint.addEventListener("click", () => window.print());
  btnStartOver.addEventListener("click", resetAll);

  loadInitialCatalog();
})();
