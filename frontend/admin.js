(() => {
  let adminPassword = "";

  const loginCard = document.getElementById("loginCard");
  const adminPanel = document.getElementById("adminPanel");
  const adminPasswordEl = document.getElementById("adminPassword");
  const btnLogin = document.getElementById("btnLogin");
  const loginStatus = document.getElementById("loginStatus");

  const groupSelect = document.getElementById("groupSelect");
  const statusFilter = document.getElementById("statusFilter");
  const btnReloadRules = document.getElementById("btnReloadRules");
  const btnValidate = document.getElementById("btnValidate");
  const btnApproveGroup = document.getElementById("btnApproveGroup");
  const adminMsg = document.getElementById("adminMsg");
  const validateOutput = document.getElementById("validateOutput");

  const sandboxText = document.getElementById("sandboxText");
  const btnSandbox = document.getElementById("btnSandbox");
  const sandboxOutput = document.getElementById("sandboxOutput");
  const rulesTbody = document.getElementById("rulesTbody");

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

  function authHeaders() {
    return {
      "Content-Type": "application/json",
      "X-Admin-Password": adminPassword,
    };
  }

  async function loadGroups() {
    const resp = await fetch("/api/groups");
    const data = await resp.json();
    clearChildren(groupSelect);
    groupSelect.appendChild(createEl("option", "Tất cả nhóm", ""));
    groupSelect.lastChild.value = "";
    (data.groups || []).forEach((g) => {
      const opt = createEl("option", `${g.group_id} (${g.group_name})`);
      opt.value = g.group_id;
      groupSelect.appendChild(opt);
    });
  }

  async function loadRules() {
    const params = new URLSearchParams();
    if (groupSelect.value) params.set("group", groupSelect.value);
    if (statusFilter.value) params.set("status", statusFilter.value);
    const resp = await fetch(`/api/admin/rules?${params.toString()}`, {
      headers: authHeaders(),
    });
    const data = await resp.json();
    if (!resp.ok) {
      adminMsg.textContent = data.detail || "Không tải được danh sách luật.";
      return;
    }
    clearChildren(rulesTbody);
    (data.rules || []).forEach((rule) => {
      const tr = document.createElement("tr");

      const tdId = document.createElement("td");
      tdId.appendChild(createEl("strong", rule.id));
      tdId.appendChild(
        createEl(
          "span",
          rule.status,
          rule.status === "verified" ? "badge badge-core" : "badge badge-draft"
        )
      );

      const tdRole = document.createElement("td");
      tdRole.textContent = `${rule.group || ""} / ${rule.role || "intermediate"}`;

      const condObj = rule.if || {};
      const condText = [
        condObj.all && condObj.all.length ? `ALL=${condObj.all.join(",")}` : "",
        condObj.any && condObj.any.length ? `ANY=${condObj.any.join(",")}` : "",
      ]
        .filter(Boolean)
        .join(" ; ");
      const tdDesc = document.createElement("td");
      tdDesc.appendChild(createEl("div", rule.name));
      tdDesc.appendChild(
        createEl("div", `${condText} -> ${rule.then.fact_id}`, "muted")
      );

      const tdCf = document.createElement("td");
      tdCf.textContent = String(rule.cf);

      const tdAct = document.createElement("td");
      const nextStatus = rule.status === "verified" ? "draft" : "verified";
      const btnToggle = createEl(
        "button",
        nextStatus === "verified" ? "Duyệt verified" : "Đưa về draft",
        "btn-secondary"
      );
      btnToggle.type = "button";
      btnToggle.addEventListener("click", async () => {
        const r = await fetch(
          `/api/admin/rules/${encodeURIComponent(rule.id)}/status`,
          {
            method: "PATCH",
            headers: authHeaders(),
            body: JSON.stringify({ status: nextStatus }),
          }
        );
        const resData = await r.json();
        adminMsg.textContent = r.ok
          ? `Đã chuyển ${rule.id} sang ${nextStatus} (sao lưu ${resData.backup}).`
          : resData.detail || "Lỗi đổi trạng thái.";
        if (r.ok) loadRules();
      });
      tdAct.appendChild(btnToggle);

      if (rule.status === "draft") {
        const btnDel = createEl("button", "Xóa", "btn-danger");
        btnDel.type = "button";
        btnDel.style.marginTop = "6px";
        btnDel.addEventListener("click", async () => {
          if (!window.confirm(`Xác nhận xóa luật draft '${rule.id}'?`)) return;
          const r = await fetch(`/api/admin/rules/${encodeURIComponent(rule.id)}`, {
            method: "DELETE",
            headers: authHeaders(),
          });
          const resData = await r.json();
          adminMsg.textContent = r.ok
            ? `Đã xóa ${rule.id} (sao lưu ${resData.backup}).`
            : resData.detail || "Không thể xóa luật.";
          if (r.ok) loadRules();
        });
        tdAct.appendChild(btnDel);
      }

      tr.appendChild(tdId);
      tr.appendChild(tdRole);
      tr.appendChild(tdDesc);
      tr.appendChild(tdCf);
      tr.appendChild(tdAct);
      rulesTbody.appendChild(tr);
    });
    adminMsg.textContent = `Đang hiển thị ${data.total} luật.`;
  }

  btnLogin.addEventListener("click", async () => {
    adminPassword = adminPasswordEl.value;
    loginStatus.textContent = "";
    const resp = await fetch("/api/admin/login", {
      method: "POST",
      headers: authHeaders(),
    });
    const data = await resp.json();
    if (!resp.ok) {
      adminPassword = "";
      loginStatus.textContent = data.detail || "Đăng nhập thất bại.";
      return;
    }
    loginCard.classList.add("hidden");
    adminPanel.classList.remove("hidden");
    await loadGroups();
    await loadRules();
  });

  btnReloadRules.addEventListener("click", loadRules);

  btnValidate.addEventListener("click", async () => {
    clearChildren(validateOutput);
    const resp = await fetch("/api/admin/knowledge/validate", {
      headers: authHeaders(),
    });
    const data = await resp.json();
    validateOutput.appendChild(
      createEl(
        "p",
        `Hợp lệ: ${data.is_valid ? "ĐẠT" : "LỖI"} | Errors: ${(data.errors || []).length} | Warnings: ${(data.warnings || []).length}`
      )
    );
    (data.errors || []).forEach((err) => {
      validateOutput.appendChild(createEl("div", `ERROR: ${err}`, "emergency-box"));
    });
    (data.warnings || []).forEach((w) => {
      validateOutput.appendChild(createEl("div", `WARNING: ${w}`, "urgent-box"));
    });
  });

  btnApproveGroup.addEventListener("click", async () => {
    const grp = groupSelect.value;
    if (!grp) {
      adminMsg.textContent = "Vui lòng chọn một nhóm bệnh cụ thể trước khi duyệt.";
      return;
    }
    if (
      !window.confirm(
        `Bạn đã đọc tools/review_rules.py và xác nhận duyệt toàn bộ nhóm '${grp}' sang verified?`
      )
    ) {
      return;
    }
    const resp = await fetch(`/api/admin/groups/${encodeURIComponent(grp)}/approve`, {
      method: "POST",
      headers: authHeaders(),
    });
    const data = await resp.json();
    adminMsg.textContent = resp.ok
      ? `Đã duyệt toàn bộ nhóm '${grp}' sang verified (sao lưu ${data.backup}).`
      : data.detail?.message || data.detail || "Không thể duyệt nhóm.";
    if (resp.ok) loadRules();
  });

  btnSandbox.addEventListener("click", async () => {
    clearChildren(sandboxOutput);
    const resp = await fetch("/api/admin/test-infer", {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({ text: sandboxText.value }),
    });
    const data = await resp.json();
    if (!resp.ok) {
      sandboxOutput.appendChild(createEl("p", data.detail || "Lỗi chạy thử."));
      return;
    }
    const diseases = (data.diseases || [])
      .map((d) => `${d.fact_id}: ${Math.round(d.cf * 100)}%`)
      .join(", ");
    sandboxOutput.appendChild(
      createEl(
        "p",
        diseases ? `Kết quả sandbox: ${diseases}` : "Không đủ cơ sở kết luận."
      )
    );
  });
})();
