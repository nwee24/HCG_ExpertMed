(() => {
  const MAX_SELECTED_SYMPTOMS = 50;
  let allSymptoms = [];
  let selectedIds = new Set();
  let currentSessionId = null;
  let currentQuestionSymptomId = null;

  const symptomTextEl = document.getElementById("symptomText");
  const symptomSearchEl = document.getElementById("symptomSearch");
  const symptomPickerEl = document.getElementById("symptomPicker");
  const btnDiagnose = document.getElementById("btnDiagnose");
  const btnReset = document.getElementById("btnReset");
  const errorBanner = document.getElementById("errorBanner");

  const redFlagSection = document.getElementById("redFlagSection");
  const questionSection = document.getElementById("questionSection");
  const questionCounter = document.getElementById("questionCounter");
  const questionText = document.getElementById("questionText");
  const btnYes = document.getElementById("btnYes");
  const btnNo = document.getElementById("btnNo");
  const btnUnknown = document.getElementById("btnUnknown");
  const btnFinish = document.getElementById("btnFinish");

  const resultSection = document.getElementById("resultSection");
  const unverifiedBadge = document.getElementById("unverifiedBadge");
  const insufficientBox = document.getElementById("insufficientBox");
  const diseasesContainer = document.getElementById("diseasesContainer");

  function clearChildren(el) {
    while (el.firstChild) {
      el.removeChild(el.firstChild);
    }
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

  function renderSymptomPicker(filterText = "") {
    clearChildren(symptomPickerEl);
    const q = filterText.trim().toLowerCase();
    const filtered = q
      ? allSymptoms.filter(
          (s) =>
            s.name.toLowerCase().includes(q) || s.id.toLowerCase().includes(q)
        )
      : allSymptoms;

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
      const span = createEl("span", sym.name);
      label.appendChild(cb);
      label.appendChild(span);
      symptomPickerEl.appendChild(label);
    });
  }

  async function loadSymptoms() {
    try {
      const resp = await fetch("/api/symptoms");
      const data = await resp.json();
      allSymptoms = data.symptoms || [];
      renderSymptomPicker();
    } catch (_err) {
      showError("Không tải được danh sách triệu chứng.");
    }
  }

  function renderRedFlags(redFlags) {
    clearChildren(redFlagSection);
    if (!redFlags || redFlags.length === 0) {
      redFlagSection.classList.add("hidden");
      return;
    }
    redFlagSection.classList.remove("hidden");
    redFlagSection.appendChild(createEl("h2", "CẢNH BÁO CẤP CỨU (RED FLAG)"));
    redFlags.forEach((item) => {
      const box = createEl("div", null);
      box.style.marginBottom = "8px";
      const title = createEl("strong", item.red_flag.name);
      box.appendChild(title);
      if (item.label) {
        box.appendChild(createEl("span", item.label, "badge badge-draft"));
      }
      box.appendChild(createEl("p", item.red_flag.message));
      box.appendChild(createEl("p", `Khoa khuyến nghị: ${item.red_flag.department}`, "muted"));
      redFlagSection.appendChild(box);
    });
  }

  function renderQuestion(data) {
    if (!data.next_question || data.should_stop) {
      questionSection.classList.add("hidden");
      currentQuestionSymptomId = null;
      return;
    }
    currentQuestionSymptomId = data.next_question.symptom_id;
    questionCounter.textContent = `Số câu đã hỏi: ${data.asked_count || 0}`;
    questionText.textContent = data.next_question.question;
    questionSection.classList.remove("hidden");
  }

  function renderListSection(parent, title, items, boxClass) {
    if (!items || items.length === 0) {
      return;
    }
    const box = createEl("div", null, boxClass);
    box.appendChild(createEl("strong", title));
    const ul = document.createElement("ul");
    ul.style.margin = "6px 0 0 18px";
    items.forEach((line) => {
      ul.appendChild(createEl("li", line));
    });
    box.appendChild(ul);
    parent.appendChild(box);
  }

  function renderResults(data) {
    resultSection.classList.remove("hidden");
    clearChildren(diseasesContainer);

    if (data.uses_unverified_rules) {
      unverifiedBadge.textContent = data.unverified_label || "chưa kiểm duyệt";
      unverifiedBadge.classList.remove("hidden");
    } else {
      unverifiedBadge.classList.add("hidden");
    }

    if (data.insufficient_evidence || !data.explanation || data.explanation.length === 0) {
      insufficientBox.textContent =
        data.message ||
        "Không đủ cơ sở để gợi ý bệnh cụ thể. Vui lòng đến cơ sở y tế để được bác sĩ thăm khám trực tiếp.";
      insufficientBox.classList.remove("hidden");
      return;
    }

    insufficientBox.classList.add("hidden");
    data.explanation.forEach((exp) => {
      const card = createEl("div", null, "disease-card");
      const titleRow = createEl("div");
      titleRow.appendChild(
        createEl("strong", `${exp.disease_name} — ${exp.cf_percent}%`)
      );
      if (exp.unverified_label) {
        titleRow.appendChild(
          createEl("span", exp.unverified_label, "badge badge-draft")
        );
      }
      card.appendChild(titleRow);
      card.appendChild(
        createEl("p", `Khoa nên khám: ${exp.department} | Mức nguy cơ: ${exp.risk_level}`, "muted")
      );
      card.appendChild(createEl("p", exp.summary_text));

      renderListSection(
        card,
        "Dấu hiệu gọi 115 ngay (Cấp cứu):",
        exp.danger_signs_emergency,
        "emergency-box"
      );
      renderListSection(
        card,
        "Dấu hiệu cần đi khám sớm:",
        exp.danger_signs_urgent,
        "urgent-box"
      );
      renderListSection(card, "Hướng dẫn chăm sóc tham khảo:", exp.care_advice, "");

      if (exp.steps && exp.steps.length > 0) {
        const details = document.createElement("details");
        details.style.marginTop = "10px";
        details.appendChild(createEl("summary", "Xem chi tiết giải thích các luật đã bắn"));
        const ul = document.createElement("ul");
        exp.steps.forEach((step) => {
          const li = document.createElement("li");
          li.appendChild(createEl("span", step.summary));
          const roleBadge = createEl(
            "span",
            step.role_label,
            step.role === "core"
              ? "badge badge-core"
              : step.role === "negative"
              ? "badge badge-negative"
              : "badge badge-support"
          );
          li.appendChild(roleBadge);
          ul.appendChild(li);
        });
        details.appendChild(ul);
        card.appendChild(details);
      }

      diseasesContainer.appendChild(card);
    });
  }

  function renderAll(data) {
    currentSessionId = data.session_id;
    renderRedFlags(data.red_flags);
    renderQuestion(data);
    renderResults(data);
  }

  async function startDiagnose() {
    showError("");
    const text = symptomTextEl.value.trim();
    if (!text && selectedIds.size === 0) {
      showError("Vui lòng nhập mô tả triệu chứng hoặc chọn ít nhất 1 triệu chứng.");
      return;
    }
    try {
      const resp = await fetch("/api/diagnose", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          text,
          selected_symptoms: Array.from(selectedIds),
        }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        showError(data.detail || "Không thể phân tích triệu chứng.");
        return;
      }
      renderAll(data);
    } catch (_err) {
      showError("Lỗi kết nối tới máy chủ.");
    }
  }

  async function sendAnswer(answer, finish = false) {
    if (!currentSessionId) return;
    showError("");
    try {
      const payload = finish
        ? { finish: true }
        : { symptom_id: currentQuestionSymptomId, answer, finish: false };
      const resp = await fetch(`/api/session/${encodeURIComponent(currentSessionId)}/answer`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await resp.json();
      if (!resp.ok) {
        showError(data.detail || "Phiên hỏi đáp đã hết hạn hoặc không hợp lệ.");
        return;
      }
      renderAll(data);
    } catch (_err) {
      showError("Lỗi kết nối tới máy chủ.");
    }
  }

  symptomSearchEl.addEventListener("input", () => {
    renderSymptomPicker(symptomSearchEl.value);
  });
  btnDiagnose.addEventListener("click", startDiagnose);
  btnReset.addEventListener("click", () => {
    symptomTextEl.value = "";
    symptomSearchEl.value = "";
    selectedIds.clear();
    currentSessionId = null;
    currentQuestionSymptomId = null;
    renderSymptomPicker();
    redFlagSection.classList.add("hidden");
    questionSection.classList.add("hidden");
    resultSection.classList.add("hidden");
    showError("");
  });
  btnYes.addEventListener("click", () => sendAnswer("yes"));
  btnNo.addEventListener("click", () => sendAnswer("no"));
  btnUnknown.addEventListener("click", () => sendAnswer("unknown"));
  btnFinish.addEventListener("click", () => sendAnswer(null, true));

  loadSymptoms();
})();
