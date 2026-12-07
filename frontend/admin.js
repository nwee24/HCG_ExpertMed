(() => {
  const SVG_NS = "http://www.w3.org/2000/svg";
  let adminPassword = "";
  let allLoadedRules = [];
  let selectedRuleId = null;
  let lastFocusedRowEl = null;

  const loginCard = document.getElementById("loginCard");
  const adminPanel = document.getElementById("adminPanel");
  const adminPasswordEl = document.getElementById("adminPassword");
  const btnLogin = document.getElementById("btnLogin");
  const loginStatus = document.getElementById("loginStatus");

  const adminBanner = document.getElementById("adminBanner");
  const adminBannerIcon = document.getElementById("adminBannerIcon");
  const adminBannerText = document.getElementById("adminBannerText");
  const btnCloseAdminBanner = document.getElementById("btnCloseAdminBanner");

  const groupSelect = document.getElementById("groupSelect");
  const statusFilter = document.getElementById("statusFilter");
  const ruleSearchInput = document.getElementById("ruleSearchInput");
  const btnReloadRules = document.getElementById("btnReloadRules");
  const btnValidate = document.getElementById("btnValidate");
  const btnToggleSandbox = document.getElementById("btnToggleSandbox");
  const btnApproveGroup = document.getElementById("btnApproveGroup");
  const adminMsg = document.getElementById("adminMsg");
  const validateOutput = document.getElementById("validateOutput");

  const sandboxCard = document.getElementById("sandboxCard");
  const sandboxText = document.getElementById("sandboxText");
  const btnSandbox = document.getElementById("btnSandbox");
  const sandboxOutput = document.getElementById("sandboxOutput");
  const rulesTbody = document.getElementById("rulesTbody");
  const rulesCountBadge = document.getElementById("rulesCountBadge");

  const drawerBackdrop = document.getElementById("drawerBackdrop");
  const ruleDrawer = document.getElementById("ruleDrawer");
  const drawerRuleId = document.getElementById("drawerRuleId");
  const drawerRuleBadges = document.getElementById("drawerRuleBadges");
  const drawerBody = document.getElementById("drawerBody");
  const drawerFoot = document.getElementById("drawerFoot");
  const btnCloseDrawer = document.getElementById("btnCloseDrawer");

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

  function createSvgIcon(symbolId, extraClass) {
    const svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("class", extraClass ? `icon ${extraClass}` : "icon");
    svg.setAttribute("aria-hidden", "true");
    const use = document.createElementNS(SVG_NS, "use");
    use.setAttribute("href", `/static/icons.svg#${symbolId}`);
    svg.appendChild(use);
    return svg;
  }

  function createBadge(text, className, symbolId) {
    const span = createEl("span", "", `badge ${className}`);
    if (symbolId) {
      const icon = createSvgIcon(symbolId);
      icon.style.width = "15px";
      icon.style.height = "15px";
      span.appendChild(icon);
    }
    span.appendChild(createEl("span", text));
    return span;
  }

  function translateHttpError(status, detail) {
    if (typeof detail === "string" && detail.trim()) {
      const low = detail.trim().toLowerCase();
      if (low === "not found") return "Không tìm thấy chức năng hoặc dữ liệu yêu cầu.";
      if (low === "internal server error") return "Máy chủ gặp lỗi tạm thời, vui lòng thử lại.";
      if (low === "unauthorized") return "Phiên đăng nhập quản trị không hợp lệ.";
      if (low === "forbidden") return "Bạn không có quyền thực hiện thao tác này.";
      if (low === "bad request") return "Dữ liệu gửi lên chưa đúng định dạng.";
      return detail;
    }
    if (detail && typeof detail === "object" && detail.message) {
      return String(detail.message);
    }
    if (status === 401 || status === 403) return "Mật khẩu quản trị không đúng hoặc đã hết hạn.";
    if (status === 404) return "Không tìm thấy dữ liệu được yêu cầu.";
    if (status === 429) return "Bạn đã thử sai quá nhiều lần. Vui lòng đợi vài phút rồi thử lại.";
    if (status === 503) return "Chức năng quản trị chưa được cấu hình mật khẩu trên máy chủ.";
    if (status >= 500) return "Máy chủ đang gặp sự cố tạm thời, vui lòng thử lại sau.";
    return "Không thể hoàn tất thao tác, vui lòng kiểm tra lại kết nối.";
  }

  function showBanner(message, isSuccess) {
    adminBannerText.textContent = message;
    adminBanner.className = isSuccess
      ? "toast-banner toast-success no-print"
      : "toast-banner toast-error no-print";
    clearChildren(adminBannerIcon);
    const use = document.createElementNS(SVG_NS, "use");
    use.setAttribute(
      "href",
      isSuccess ? "/static/icons.svg#check" : "/static/icons.svg#alert-triangle"
    );
    adminBannerIcon.appendChild(use);
    adminBanner.classList.remove("hidden");
  }

  function hideBanner() {
    adminBanner.classList.add("hidden");
    adminBannerText.textContent = "";
  }

  function authHeaders() {
    return {
      "Content-Type": "application/json",
      "X-Admin-Password": adminPassword,
    };
  }

  async function safeJson(resp) {
    try {
      return await resp.json();
    } catch (_err) {
      return {};
    }
  }

  function formatConditionSummary(rule) {
    const condObj = rule.if || {};
    const condParts = [];
    if (condObj.all && condObj.all.length) condParts.push(`ALL=[${condObj.all.join(", ")}]`);
    if (condObj.any && condObj.any.length) condParts.push(`ANY=[${condObj.any.join(", ")}]`);
    if (condObj.not && condObj.not.length) condParts.push(`NOT=[${condObj.not.join(", ")}]`);
    const targetFact = rule.then && rule.then.fact_id ? rule.then.fact_id : "";
    return `${condParts.join(" ; ")} -> ${targetFact}`;
  }

  function closeDrawer() {
    drawerBackdrop.classList.add("hidden");
    ruleDrawer.classList.add("hidden");
    selectedRuleId = null;
    document.querySelectorAll(".rule-row.is-selected").forEach((tr) => {
      tr.classList.remove("is-selected");
    });
    if (lastFocusedRowEl && typeof lastFocusedRowEl.focus === "function") {
      lastFocusedRowEl.focus();
      lastFocusedRowEl = null;
    }
  }

  function openRuleDrawer(rule, rowEl) {
    selectedRuleId = rule.id;
    lastFocusedRowEl = rowEl || null;
    document.querySelectorAll(".rule-row.is-selected").forEach((tr) => {
      tr.classList.remove("is-selected");
    });
    if (rowEl) rowEl.classList.add("is-selected");

    drawerRuleId.textContent = rule.id;
    clearChildren(drawerRuleBadges);
    drawerRuleBadges.appendChild(
      createBadge(
        rule.status === "verified" ? "verified (đã duyệt)" : "draft (chưa kiểm duyệt)",
        rule.status === "verified" ? "badge-verified" : "badge-draft",
        rule.status === "verified" ? "check" : "clock"
      )
    );
    const roleVal = rule.role || "intermediate";
    const roleClass =
      roleVal === "core"
        ? "badge-core"
        : roleVal === "negative"
        ? "badge-negative"
        : "badge-support";
    drawerRuleBadges.appendChild(
      createBadge(
        roleVal,
        roleClass,
        roleVal === "core" ? "shield" : roleVal === "negative" ? "alert-triangle" : "info"
      )
    );

    clearChildren(drawerBody);
    const addDetailBlock = (label, valueEl) => {
      const wrap = createEl("div", null);
      wrap.style.marginBottom = "16px";
      wrap.appendChild(createEl("div", label, "caption"));
      wrap.lastChild.style.fontWeight = "600";
      wrap.lastChild.style.marginBottom = "4px";
      wrap.appendChild(valueEl);
      drawerBody.appendChild(wrap);
    };

    addDetailBlock("Tên luật", createEl("div", rule.name || "—"));
    addDetailBlock("Nhóm bệnh", createEl("div", rule.group || "—"));
    addDetailBlock(
      "Độ chắc chắn (CF) & Ưu tiên",
      createEl("div", `CF: ${rule.cf} · Priority: ${rule.priority ?? "—"}`)
    );
    addDetailBlock("Điều kiện kích hoạt", createEl("div", formatConditionSummary(rule)));

    if (rule.evidence) {
      addDetailBlock("Trích dẫn y khoa (evidence)", createEl("div", rule.evidence));
    }

    const src = rule.source || {};
    const srcDiv = createEl("div", null);
    srcDiv.appendChild(createEl("div", src.title || "Chưa có tiêu đề nguồn"));
    if (src.url && /^https?:\/\//i.test(src.url)) {
      const a = createEl("a", src.url, "rule-source-link");
      a.href = src.url;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      srcDiv.appendChild(a);
    }
    addDetailBlock("Nguồn tài liệu", srcDiv);

    clearChildren(drawerFoot);
    const nextStatus = rule.status === "verified" ? "draft" : "verified";
    const btnToggle = createEl(
      "button",
      nextStatus === "verified" ? "Duyệt sang verified" : "Đưa về draft",
      nextStatus === "verified" ? "btn btn-primary" : "btn btn-outline"
    );
    btnToggle.type = "button";
    btnToggle.addEventListener("click", async () => {
      btnToggle.disabled = true;
      try {
        const r = await fetch(`/api/admin/rules/${encodeURIComponent(rule.id)}/status`, {
          method: "PATCH",
          headers: authHeaders(),
          body: JSON.stringify({ status: nextStatus }),
        });
        const resData = await safeJson(r);
        if (!r.ok) {
          showBanner(translateHttpError(r.status, resData.detail), false);
          return;
        }
        showBanner(`Đã chuyển ${rule.id} sang ${nextStatus} (sao lưu ${resData.backup}).`, true);
        await loadRules();
        const updated = allLoadedRules.find((item) => item.id === rule.id);
        if (updated) openRuleDrawer(updated, null);
        else closeDrawer();
      } catch (_err) {
        showBanner("Mất kết nối tới máy chủ khi đổi trạng thái luật.", false);
      } finally {
        btnToggle.disabled = false;
      }
    });
    drawerFoot.appendChild(btnToggle);

    if (rule.status === "draft") {
      const btnDel = createEl("button", "Xóa luật draft", "btn btn-danger");
      btnDel.type = "button";
      btnDel.addEventListener("click", async () => {
        if (!window.confirm(`Xác nhận xóa luật draft '${rule.id}'?`)) return;
        btnDel.disabled = true;
        try {
          const r = await fetch(`/api/admin/rules/${encodeURIComponent(rule.id)}`, {
            method: "DELETE",
            headers: authHeaders(),
          });
          const resData = await safeJson(r);
          if (!r.ok) {
            showBanner(translateHttpError(r.status, resData.detail), false);
            return;
          }
          showBanner(`Đã xóa ${rule.id} (sao lưu ${resData.backup}).`, true);
          closeDrawer();
          await loadRules();
        } catch (_err) {
          showBanner("Mất kết nối tới máy chủ khi xóa luật.", false);
        } finally {
          btnDel.disabled = false;
        }
      });
      drawerFoot.appendChild(btnDel);
    }

    drawerBackdrop.classList.remove("hidden");
    ruleDrawer.classList.remove("hidden");
    btnCloseDrawer.focus();
  }

  function renderRulesTable() {
    const q = ruleSearchInput.value.trim().toLowerCase();
    const filtered = allLoadedRules.filter((rule) => {
      if (!q) return true;
      const hay = [
        rule.id || "",
        rule.name || "",
        rule.group || "",
        rule.then ? rule.then.fact_id || "" : "",
      ]
        .join(" ")
        .toLowerCase();
      return hay.includes(q);
    });

    clearChildren(rulesTbody);
    rulesCountBadge.textContent = `${filtered.length} luật`;

    if (filtered.length === 0) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 8;
      td.textContent = "Không có luật nào phù hợp với bộ lọc hiện tại.";
      td.className = "caption";
      tr.appendChild(td);
      rulesTbody.appendChild(tr);
      adminMsg.textContent = `Đang hiển thị 0 / ${allLoadedRules.length} luật.`;
      return;
    }

    filtered.forEach((rule) => {
      const tr = document.createElement("tr");
      tr.className = "rule-row" + (selectedRuleId === rule.id ? " is-selected" : "");
      tr.tabIndex = 0;
      tr.setAttribute("aria-label", `Mở chi tiết luật ${rule.id}`);

      const tdId = createEl("td", rule.id, "rule-id-text");
      const tdName = createEl("td", rule.name || "");
      const tdGroup = createEl("td", rule.group || "—");

      const tdRole = document.createElement("td");
      const roleVal = rule.role || "intermediate";
      const roleClass =
        roleVal === "core"
          ? "badge-core"
          : roleVal === "negative"
          ? "badge-negative"
          : "badge-support";
      const roleIcon =
        roleVal === "core" ? "shield" : roleVal === "negative" ? "alert-triangle" : "info";
      tdRole.appendChild(createBadge(roleVal, roleClass, roleIcon));

      const tdCond = createEl("td", formatConditionSummary(rule), "rule-cond-text");

      const tdCf = createEl("td", String(rule.cf));
      tdCf.style.fontVariantNumeric = "tabular-nums";
      tdCf.style.fontWeight = "600";

      const tdSource = document.createElement("td");
      const src = rule.source || {};
      if (src.url && /^https?:\/\//i.test(src.url)) {
        const link = createEl("a", src.title || "Tài liệu", "rule-source-link");
        link.href = src.url;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.addEventListener("click", (e) => e.stopPropagation());
        tdSource.appendChild(link);
      } else {
        tdSource.textContent = src.title || "—";
      }

      const tdStatus = document.createElement("td");
      tdStatus.appendChild(
        createBadge(
          rule.status === "verified" ? "verified" : "draft",
          rule.status === "verified" ? "badge-verified" : "badge-draft",
          rule.status === "verified" ? "check" : "clock"
        )
      );

      tr.appendChild(tdId);
      tr.appendChild(tdName);
      tr.appendChild(tdGroup);
      tr.appendChild(tdRole);
      tr.appendChild(tdCond);
      tr.appendChild(tdCf);
      tr.appendChild(tdSource);
      tr.appendChild(tdStatus);

      tr.addEventListener("click", () => openRuleDrawer(rule, tr));
      tr.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          openRuleDrawer(rule, tr);
        }
      });

      rulesTbody.appendChild(tr);
    });

    adminMsg.textContent = `Đang hiển thị ${filtered.length} / ${allLoadedRules.length} luật.`;
  }

  async function loadGroups() {
    const resp = await fetch("/api/groups");
    const data = await safeJson(resp);
    if (!resp.ok) {
      showBanner(translateHttpError(resp.status, data.detail), false);
      return;
    }
    clearChildren(groupSelect);
    const optAll = createEl("option", "Tất cả nhóm");
    optAll.value = "";
    groupSelect.appendChild(optAll);
    (data.groups || []).forEach((g) => {
      const opt = createEl("option", `${g.group_id} — ${g.group_name}`);
      opt.value = g.group_id;
      groupSelect.appendChild(opt);
    });
  }

  async function loadRules() {
    const params = new URLSearchParams();
    if (groupSelect.value) params.set("group", groupSelect.value);
    if (statusFilter.value) params.set("status", statusFilter.value);
    try {
      const resp = await fetch(`/api/admin/rules?${params.toString()}`, {
        headers: authHeaders(),
      });
      const data = await safeJson(resp);
      if (!resp.ok) {
        showBanner(translateHttpError(resp.status, data.detail), false);
        return;
      }
      allLoadedRules = data.rules || [];
      renderRulesTable();
    } catch (_err) {
      showBanner("Không thể kết nối máy chủ để tải danh sách luật.", false);
    }
  }

  async function handleLogin() {
    hideBanner();
    loginStatus.classList.add("hidden");
    adminPassword = adminPasswordEl.value;
    btnLogin.disabled = true;
    try {
      const resp = await fetch("/api/admin/login", {
        method: "POST",
        headers: authHeaders(),
      });
      const data = await safeJson(resp);
      if (!resp.ok) {
        adminPassword = "";
        loginStatus.textContent = translateHttpError(resp.status, data.detail);
        loginStatus.classList.remove("hidden");
        return;
      }
      loginCard.classList.add("hidden");
      adminPanel.classList.remove("hidden");
      await loadGroups();
      await loadRules();
    } catch (_err) {
      adminPassword = "";
      loginStatus.textContent = "Không thể kết nối tới máy chủ để đăng nhập.";
      loginStatus.classList.remove("hidden");
    } finally {
      btnLogin.disabled = false;
    }
  }

  btnCloseAdminBanner.addEventListener("click", hideBanner);
  btnCloseDrawer.addEventListener("click", closeDrawer);
  drawerBackdrop.addEventListener("click", closeDrawer);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !ruleDrawer.classList.contains("hidden")) {
      closeDrawer();
    }
  });

  btnToggleSandbox.addEventListener("click", () => {
    const isHidden = sandboxCard.classList.toggle("hidden");
    btnToggleSandbox.setAttribute("aria-expanded", String(!isHidden));
    if (!isHidden) sandboxText.focus();
  });

  btnLogin.addEventListener("click", handleLogin);
  adminPasswordEl.addEventListener("keydown", (e) => {
    if (e.key === "Enter") handleLogin();
  });

  btnReloadRules.addEventListener("click", loadRules);
  groupSelect.addEventListener("change", loadRules);
  statusFilter.addEventListener("change", loadRules);
  ruleSearchInput.addEventListener("input", renderRulesTable);

  btnValidate.addEventListener("click", async () => {
    clearChildren(validateOutput);
    btnValidate.disabled = true;
    try {
      const resp = await fetch("/api/admin/knowledge/validate", {
        headers: authHeaders(),
      });
      const data = await safeJson(resp);
      if (!resp.ok) {
        showBanner(translateHttpError(resp.status, data.detail), false);
        return;
      }
      const errs = data.errors || [];
      const warns = data.warnings || [];
      const summaryBox = createEl(
        "div",
        "",
        data.is_valid ? "alert-box alert-info" : "alert-box alert-red-active"
      );
      const summaryTitle = createEl("div", "", "alert-title");
      summaryTitle.appendChild(createSvgIcon(data.is_valid ? "check" : "alert-triangle"));
      summaryTitle.appendChild(
        createEl(
          "span",
          `Kết quả Validate: ${data.is_valid ? "ĐẠT (0 lỗi)" : "KHÔNG ĐẠT"} · Lỗi: ${errs.length} · Cảnh báo: ${warns.length}`
        )
      );
      summaryBox.appendChild(summaryTitle);
      validateOutput.appendChild(summaryBox);

      errs.forEach((err) => {
        const box = createEl("div", "", "alert-box alert-red-active");
        const title = createEl("div", "", "alert-title");
        title.appendChild(createSvgIcon("alert-triangle"));
        title.appendChild(createEl("span", `Lỗi: ${err}`));
        box.appendChild(title);
        validateOutput.appendChild(box);
      });

      warns.forEach((w) => {
        const box = createEl("div", "", "alert-box alert-amber");
        const title = createEl("div", "", "alert-title");
        title.appendChild(createSvgIcon("info"));
        title.appendChild(createEl("span", `Cảnh báo: ${w}`));
        box.appendChild(title);
        validateOutput.appendChild(box);
      });
    } catch (_err) {
      showBanner("Không thể chạy Validate do lỗi kết nối máy chủ.", false);
    } finally {
      btnValidate.disabled = false;
    }
  });

  btnApproveGroup.addEventListener("click", async () => {
    const grp = groupSelect.value;
    if (!grp) {
      showBanner("Vui lòng chọn một nhóm bệnh cụ thể trước khi duyệt cả nhóm.", false);
      return;
    }
    btnApproveGroup.disabled = true;
    try {
      const countResp = await fetch(
        `/api/admin/rules?group=${encodeURIComponent(grp)}`,
        { headers: authHeaders() }
      );
      const countData = await safeJson(countResp);
      if (!countResp.ok) {
        showBanner(translateHttpError(countResp.status, countData.detail), false);
        return;
      }
      const groupRules = countData.rules || [];
      const draftCount = groupRules.filter((r) => r.status === "draft").length;
      if (draftCount === 0) {
        showBanner(`Nhóm '${grp}' hiện không còn luật draft nào cần duyệt.`, true);
        return;
      }
      const confirmed = window.confirm(
        `Bạn đã đọc tools/review_rules.py và xác nhận duyệt nhóm '${grp}' (${draftCount} luật draft sẽ chuyển sang verified, trên tổng ${groupRules.length} luật)?`
      );
      if (!confirmed) return;

      const resp = await fetch(`/api/admin/groups/${encodeURIComponent(grp)}/approve`, {
        method: "POST",
        headers: authHeaders(),
      });
      const data = await safeJson(resp);
      if (!resp.ok) {
        showBanner(translateHttpError(resp.status, data.detail), false);
        return;
      }
      showBanner(
        `Đã duyệt ${draftCount} luật draft của nhóm '${grp}' sang verified (sao lưu ${data.backup}).`,
        true
      );
      await loadRules();
    } catch (_err) {
      showBanner("Không thể duyệt nhóm do lỗi kết nối máy chủ.", false);
    } finally {
      btnApproveGroup.disabled = false;
    }
  });

  async function runSandbox() {
    clearChildren(sandboxOutput);
    btnSandbox.disabled = true;
    try {
      const resp = await fetch("/api/admin/test-infer", {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify({ text: sandboxText.value }),
      });
      const data = await safeJson(resp);
      if (!resp.ok) {
        sandboxOutput.appendChild(
          createEl("div", translateHttpError(resp.status, data.detail), "alert-box alert-red-active")
        );
        return;
      }
      if ((data.red_flags || []).length > 0) {
        const rfBox = createEl("div", "", "alert-box alert-red-active");
        const rfTitle = createEl("div", "", "alert-title");
        rfTitle.appendChild(createSvgIcon("alert-triangle"));
        rfTitle.appendChild(
          createEl(
            "span",
            `Cờ đỏ kích hoạt: ${data.red_flags.map((rf) => rf.red_flag.title || rf.red_flag.id).join(", ")}`
          )
        );
        rfBox.appendChild(rfTitle);
        sandboxOutput.appendChild(rfBox);
      }

      const diseases = data.diseases || [];
      if (diseases.length === 0) {
        sandboxOutput.appendChild(
          createEl("div", "Không đủ cơ sở kết luận bệnh cụ thể.", "alert-box alert-neutral")
        );
        return;
      }

      const outBox = createEl("div", "", "alert-box alert-info");
      const listText = diseases
        .map((d) => `${d.disease_name || d.fact_id} (${d.fact_id}): ${Math.round(d.cf * 100)}%`)
        .join(" | ");
      outBox.appendChild(createEl("div", `Kết quả sandbox: ${listText}`));
      sandboxOutput.appendChild(outBox);
    } catch (_err) {
      sandboxOutput.appendChild(
        createEl("div", "Không thể chạy thử suy diễn do lỗi kết nối máy chủ.", "alert-box alert-red-active")
      );
    } finally {
      btnSandbox.disabled = false;
    }
  }

  btnSandbox.addEventListener("click", runSandbox);
  sandboxText.addEventListener("keydown", (e) => {
    if (e.key === "Enter") runSandbox();
  });
})();
