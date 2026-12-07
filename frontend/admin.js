(() => {
  const SVG_NS = "http://www.w3.org/2000/svg";
  let adminPassword = "";
  let allLoadedRules = [];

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
  const btnApproveGroup = document.getElementById("btnApproveGroup");
  const adminMsg = document.getElementById("adminMsg");
  const validateOutput = document.getElementById("validateOutput");

  const sandboxText = document.getElementById("sandboxText");
  const btnSandbox = document.getElementById("btnSandbox");
  const sandboxOutput = document.getElementById("sandboxOutput");
  const rulesTbody = document.getElementById("rulesTbody");
  const rulesCountBadge = document.getElementById("rulesCountBadge");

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
      td.colSpan = 5;
      td.textContent = "Không có luật nào phù hợp với bộ lọc hiện tại.";
      td.className = "caption";
      tr.appendChild(td);
      rulesTbody.appendChild(tr);
      adminMsg.textContent = `Đang hiển thị 0 / ${allLoadedRules.length} luật.`;
      return;
    }

    filtered.forEach((rule) => {
      const tr = document.createElement("tr");

      // Cột 1: Mã & Trạng thái
      const tdId = document.createElement("td");
      tdId.appendChild(createEl("div", rule.id, "rule-id-text"));
      tdId.appendChild(
        createBadge(
          rule.status === "verified" ? "verified (đã duyệt)" : "draft (chưa kiểm duyệt)",
          rule.status === "verified" ? "badge-verified" : "badge-draft",
          rule.status === "verified" ? "check" : "clock"
        )
      );

      // Cột 2: Nhóm & Vai trò
      const tdRole = document.createElement("td");
      tdRole.appendChild(createEl("div", rule.group || "—", "rule-id-text"));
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

      // Cột 3: Tên luật, Điều kiện & Nguồn
      const tdDesc = document.createElement("td");
      tdDesc.appendChild(createEl("div", rule.name || ""));
      const condObj = rule.if || {};
      const condParts = [];
      if (condObj.all && condObj.all.length) condParts.push(`ALL=[${condObj.all.join(", ")}]`);
      if (condObj.any && condObj.any.length) condParts.push(`ANY=[${condObj.any.join(", ")}]`);
      if (condObj.not && condObj.not.length) condParts.push(`NOT=[${condObj.not.join(", ")}]`);
      const targetFact = rule.then && rule.then.fact_id ? rule.then.fact_id : "";
      tdDesc.appendChild(
        createEl("div", `${condParts.join(" ; ")} -> ${targetFact}`, "rule-cond-text")
      );

      const src = rule.source || {};
      if (src.title || src.url) {
        const srcWrap = createEl("div", "", "rule-meta-text");
        srcWrap.appendChild(createEl("span", `Nguồn: ${src.title || "Tài liệu"}`));
        if (src.url && /^https?:\/\//i.test(src.url)) {
          srcWrap.appendChild(createEl("span", " · "));
          const link = createEl("a", "Xem tài liệu", "rule-source-link");
          link.href = src.url;
          link.target = "_blank";
          link.rel = "noopener noreferrer";
          srcWrap.appendChild(link);
        }
        tdDesc.appendChild(srcWrap);
      }

      // Cột 4: CF
      const tdCf = document.createElement("td");
      tdCf.textContent = String(rule.cf);
      tdCf.style.fontVariantNumeric = "tabular-nums";
      tdCf.style.fontWeight = "600";

      // Cột 5: Thao tác
      const tdAct = document.createElement("td");
      const actWrap = createEl("div", "", "admin-row-actions");
      const nextStatus = rule.status === "verified" ? "draft" : "verified";
      const btnToggle = createEl(
        "button",
        nextStatus === "verified" ? "Duyệt verified" : "Đưa về draft",
        nextStatus === "verified" ? "btn btn-secondary" : "btn btn-outline"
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
        } catch (_err) {
          showBanner("Mất kết nối tới máy chủ khi đổi trạng thái luật.", false);
        } finally {
          btnToggle.disabled = false;
        }
      });
      actWrap.appendChild(btnToggle);

      if (rule.status === "draft") {
        const btnDel = createEl("button", "Xóa", "btn btn-danger");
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
            await loadRules();
          } catch (_err) {
            showBanner("Mất kết nối tới máy chủ khi xóa luật.", false);
          } finally {
            btnDel.disabled = false;
          }
        });
        actWrap.appendChild(btnDel);
      }

      tdAct.appendChild(actWrap);

      tr.appendChild(tdId);
      tr.appendChild(tdRole);
      tr.appendChild(tdDesc);
      tr.appendChild(tdCf);
      tr.appendChild(tdAct);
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
