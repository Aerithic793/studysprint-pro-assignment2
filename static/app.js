const { useEffect, useMemo, useState } = React;
const h = React.createElement;

const emptyCard = {
  question: "",
  answer: "",
  category: "",
  mastered: false,
};

function App() {
  const [token, setToken] = useState(() => localStorage.getItem("studysprint_token") || "");
  const [user, setUser] = useState(() => {
    const saved = localStorage.getItem("studysprint_user");
    return saved ? JSON.parse(saved) : null;
  });
  const [authMode, setAuthMode] = useState("login");
  const [authForm, setAuthForm] = useState({
    name: "",
    email: "student@studysprint.local",
    password: "student12345",
  });
  const [cards, setCards] = useState([]);
  const [categoryOptions, setCategoryOptions] = useState(["All"]);
  const [history, setHistory] = useState([]);
  const [users, setUsers] = useState([]);
  const [filters, setFilters] = useState({ search: "", category: "All", mastered: "All" });
  const [cardForm, setCardForm] = useState(emptyCard);
  const [editingId, setEditingId] = useState(null);
  const [flippedIds, setFlippedIds] = useState(new Set());
  const [studyIndex, setStudyIndex] = useState(0);
  const [studyRevealed, setStudyRevealed] = useState(false);
  const [status, setStatus] = useState({ message: "", tone: "info" });
  const [loading, setLoading] = useState(false);

  const isAdmin = user?.role === "admin";

  async function api(path, options = {}) {
    const response = await fetch(path, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(options.headers || {}),
      },
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.error || "Request failed.");
    }
    return data;
  }

  function showStatus(message, tone = "info") {
    setStatus({ message, tone });
    window.clearTimeout(showStatus.timer);
    showStatus.timer = window.setTimeout(() => setStatus({ message: "", tone: "info" }), 4200);
  }

  async function loadData() {
    if (!token) return;
    setLoading(true);
    try {
      const query = new URLSearchParams();
      if (filters.search) query.set("search", filters.search);
      if (filters.category !== "All") query.set("category", filters.category);
      if (filters.mastered !== "All") query.set("mastered", filters.mastered);

      const [cardRows, allCards, historyRows] = await Promise.all([
        api(`/api/cards?${query.toString()}`),
        api("/api/cards"),
        api("/api/history"),
      ]);
      setCards(cardRows);
      setCategoryOptions([
        "All",
        ...Array.from(new Set(allCards.map((card) => card.category).filter(Boolean))).sort(),
      ]);
      setHistory(historyRows);

      if (isAdmin) {
        setUsers(await api("/api/admin/users"));
      }
    } catch (error) {
      showStatus(error.message, "error");
      if (error.message.toLowerCase().includes("session")) {
        logout();
      }
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadData();
  }, [token, filters.search, filters.category, filters.mastered, user?.role]);

  const studyCards = useMemo(() => cards.filter((card) => !card.mastered), [cards]);
  const currentStudyCard = studyCards[studyIndex] || null;
  const masteredCount = cards.filter((card) => card.mastered).length;

  async function submitAuth(event) {
    event.preventDefault();
    try {
      const path = authMode === "login" ? "/api/auth/login" : "/api/auth/register";
      const payload =
        authMode === "login"
          ? { email: authForm.email, password: authForm.password }
          : authForm;
      const result = await fetch(path, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }).then(async (response) => {
        const data = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(data.error || "Authentication failed.");
        return data;
      });
      localStorage.setItem("studysprint_token", result.token);
      localStorage.setItem("studysprint_user", JSON.stringify(result.user));
      setToken(result.token);
      setUser(result.user);
      showStatus(`Welcome, ${result.user.name}.`, "success");
    } catch (error) {
      showStatus(error.message, "error");
    }
  }

  function logout() {
    localStorage.removeItem("studysprint_token");
    localStorage.removeItem("studysprint_user");
    setToken("");
    setUser(null);
    setCards([]);
    setHistory([]);
    setUsers([]);
  }

  async function submitCard(event) {
    event.preventDefault();
    const payload = {
      question: cardForm.question.trim(),
      answer: cardForm.answer.trim(),
      category: cardForm.category.trim() || "General",
      mastered: Boolean(cardForm.mastered),
    };
    if (!payload.question || !payload.answer) {
      showStatus("Question and answer are required.", "error");
      return;
    }

    try {
      if (editingId) {
        await api(`/api/cards/${editingId}`, { method: "PUT", body: JSON.stringify(payload) });
        showStatus("Flashcard updated.", "success");
      } else {
        await api("/api/cards", { method: "POST", body: JSON.stringify(payload) });
        showStatus("Flashcard created.", "success");
      }
      setEditingId(null);
      setCardForm(emptyCard);
      await loadData();
    } catch (error) {
      showStatus(error.message, "error");
    }
  }

  function editCard(card) {
    setEditingId(card.id);
    setCardForm({
      question: card.question,
      answer: card.answer,
      category: card.category,
      mastered: card.mastered,
    });
    document.getElementById("card-form-panel")?.scrollIntoView({ behavior: "smooth" });
  }

  async function deleteCard(cardId) {
    if (!window.confirm("Delete this flashcard?")) return;
    try {
      await api(`/api/cards/${cardId}`, { method: "DELETE" });
      showStatus("Flashcard deleted.", "success");
      if (editingId === cardId) {
        setEditingId(null);
        setCardForm(emptyCard);
      }
      await loadData();
    } catch (error) {
      showStatus(error.message, "error");
    }
  }

  async function toggleMastered(card) {
    try {
      await api(`/api/cards/${card.id}`, {
        method: "PUT",
        body: JSON.stringify({ mastered: !card.mastered }),
      });
      showStatus(card.mastered ? "Card returned to review." : "Card marked mastered.", "success");
      await loadData();
    } catch (error) {
      showStatus(error.message, "error");
    }
  }

  async function revealCard(cardId, source = "deck") {
    setFlippedIds((previous) => {
      const next = new Set(previous);
      next.has(cardId) ? next.delete(cardId) : next.add(cardId);
      return next;
    });
    try {
      await api("/api/history", {
        method: "POST",
        body: JSON.stringify({ flashcard_id: cardId, action: source === "study" ? "revealed" : "viewed" }),
      });
      setHistory(await api("/api/history"));
    } catch (error) {
      showStatus(error.message, "error");
    }
  }

  async function updateUser(target, changes) {
    try {
      await api(`/api/admin/users/${target.id}`, {
        method: "PUT",
        body: JSON.stringify({ ...target, ...changes }),
      });
      showStatus("User updated.", "success");
      setUsers(await api("/api/admin/users"));
    } catch (error) {
      showStatus(error.message, "error");
    }
  }

  async function deleteUser(target) {
    if (!window.confirm(`Delete ${target.email} and related records?`)) return;
    try {
      await api(`/api/admin/users/${target.id}`, { method: "DELETE" });
      showStatus("User deleted.", "success");
      setUsers(await api("/api/admin/users"));
      await loadData();
    } catch (error) {
      showStatus(error.message, "error");
    }
  }

  async function deleteHistory(historyId) {
    try {
      await api(`/api/history/${historyId}`, { method: "DELETE" });
      showStatus("History row deleted.", "success");
      setHistory(await api("/api/history"));
    } catch (error) {
      showStatus(error.message, "error");
    }
  }

  async function updateHistory(historyId, action) {
    try {
      await api(`/api/history/${historyId}`, {
        method: "PUT",
        body: JSON.stringify({ action }),
      });
      showStatus("History row updated.", "success");
      setHistory(await api("/api/history"));
    } catch (error) {
      showStatus(error.message, "error");
    }
  }

  function nextStudyCard() {
    if (!studyCards.length) return;
    setStudyIndex((studyIndex + 1) % studyCards.length);
    setStudyRevealed(false);
  }

  async function revealStudy() {
    if (!currentStudyCard) return;
    setStudyRevealed(true);
    await revealCard(currentStudyCard.id, "study");
  }

  if (!token || !user) {
    return h(AuthScreen, {
      authMode,
      setAuthMode,
      authForm,
      setAuthForm,
      submitAuth,
      status,
    });
  }

  return h(
    "div",
    { className: "app-shell" },
    h(Header, { user, logout }),
    status.message && h("div", { className: `status ${status.tone}` }, status.message),
    h(
      "main",
      { className: "layout" },
      h(
        "section",
        { className: "workspace" },
        h(SummaryStrip, {
          total: cards.length,
          mastered: masteredCount,
          active: cards.length - masteredCount,
          history: history.length,
        }),
        h(FilterBar, { filters, setFilters, categories: categoryOptions, loading }),
        h(CardGrid, {
          cards,
          flippedIds,
          revealCard,
          editCard,
          deleteCard,
          toggleMastered,
          loading,
          isAdmin,
        })
      ),
      h(
        "aside",
        { className: "side-column" },
        h(CardForm, {
          cardForm,
          setCardForm,
          submitCard,
          editingId,
          cancelEdit: () => {
            setEditingId(null);
            setCardForm(emptyCard);
          },
        }),
        h(StudyPanel, {
          currentStudyCard,
          studyCards,
          studyIndex,
          studyRevealed,
          revealStudy,
          nextStudyCard,
          toggleMastered,
        }),
        h(HistoryPanel, { history, isAdmin, deleteHistory, updateHistory })
      )
    ),
    isAdmin && h(AdminPanel, { users, updateUser, deleteUser })
  );
}

function AuthScreen({ authMode, setAuthMode, authForm, setAuthForm, submitAuth, status }) {
  return h(
    "main",
    { className: "auth-screen" },
    h(
      "section",
      { className: "auth-panel" },
      h("div", { className: "brand-mark" }, "StudySprint Pro"),
      h("h1", null, "Flashcard Learning Dashboard"),
      h(
        "div",
        { className: "auth-tabs" },
        h("button", { className: authMode === "login" ? "active" : "", onClick: () => setAuthMode("login") }, "Login"),
        h("button", { className: authMode === "register" ? "active" : "", onClick: () => setAuthMode("register") }, "Register")
      ),
      status.message && h("div", { className: `status ${status.tone}` }, status.message),
      h(
        "form",
        { onSubmit: submitAuth, className: "auth-form" },
        authMode === "register" &&
          h("input", {
            value: authForm.name,
            placeholder: "Name",
            onChange: (event) => setAuthForm({ ...authForm, name: event.target.value }),
          }),
        h("input", {
          value: authForm.email,
          placeholder: "Email",
          onChange: (event) => setAuthForm({ ...authForm, email: event.target.value }),
        }),
        h("input", {
          value: authForm.password,
          type: "password",
          placeholder: "Password",
          onChange: (event) => setAuthForm({ ...authForm, password: event.target.value }),
        }),
        h("button", { className: "primary", type: "submit" }, authMode === "login" ? "Login" : "Create Account")
      ),
      h("div", { className: "demo-logins" }, "Demo admin: admin@studysprint.local / admin12345")
    )
  );
}

function Header({ user, logout }) {
  return h(
    "header",
    { className: "topbar" },
    h("div", null, h("strong", null, "StudySprint Pro"), h("span", null, "Assignment 2")),
    h(
      "div",
      { className: "user-chip" },
      h("span", null, `${user.name} (${user.role})`),
      h("button", { onClick: logout }, "Logout")
    )
  );
}

function SummaryStrip({ total, mastered, active, history }) {
  return h(
    "div",
    { className: "summary-strip" },
    ["Cards", "Mastered", "Active", "History"].map((label, index) =>
      h(
        "article",
        { key: label },
        h("span", null, label),
        h("strong", null, [total, mastered, active, history][index])
      )
    )
  );
}

function FilterBar({ filters, setFilters, categories, loading }) {
  return h(
    "div",
    { className: "filter-bar" },
    h("input", {
      value: filters.search,
      placeholder: "Live search by question, answer, or category",
      onChange: (event) => setFilters({ ...filters, search: event.target.value }),
    }),
    h(
      "select",
      {
        value: filters.category,
        onChange: (event) => setFilters({ ...filters, category: event.target.value }),
      },
      categories.map((category) => h("option", { key: category, value: category }, category))
    ),
    h(
      "select",
      {
        value: filters.mastered,
        onChange: (event) => setFilters({ ...filters, mastered: event.target.value }),
      },
      h("option", { value: "All" }, "All status"),
      h("option", { value: "false" }, "Active"),
      h("option", { value: "true" }, "Mastered")
    ),
    loading && h("span", { className: "loading-pill" }, "Loading")
  );
}

function CardGrid({ cards, flippedIds, revealCard, editCard, deleteCard, toggleMastered, loading, isAdmin }) {
  if (loading) {
    return h("div", { className: "card-grid" }, [1, 2, 3].map((item) => h("div", { key: item, className: "skeleton" })));
  }
  if (!cards.length) {
    return h("div", { className: "empty-state" }, h("h2", null, "No matching flashcards"), h("p", null, "Create a card or adjust the filters."));
  }
  return h(
    "div",
    { className: "card-grid" },
    cards.map((card) =>
      h(
        "article",
        { key: card.id, className: `flashcard ${card.mastered ? "mastered" : ""}` },
        h(
          "button",
          { className: `flip-surface ${flippedIds.has(card.id) ? "flipped" : ""}`, onClick: () => revealCard(card.id) },
          h("div", { className: "face front" }, h("span", null, card.category), h("h3", null, card.question), isAdmin && h("small", null, card.owner_email)),
          h("div", { className: "face back" }, h("span", null, "Answer"), h("p", null, card.answer))
        ),
        h(
          "div",
          { className: "card-actions" },
          h("button", { onClick: () => editCard(card) }, "Edit"),
          h("button", { onClick: () => toggleMastered(card) }, card.mastered ? "Review" : "Mastered"),
          h("button", { className: "danger", onClick: () => deleteCard(card.id) }, "Delete")
        )
      )
    )
  );
}

function CardForm({ cardForm, setCardForm, submitCard, editingId, cancelEdit }) {
  return h(
    "section",
    { className: "panel", id: "card-form-panel" },
    h("h2", null, editingId ? "Edit Flashcard" : "New Flashcard"),
    h(
      "form",
      { onSubmit: submitCard, className: "stack-form" },
      h("input", {
        value: cardForm.question,
        placeholder: "Question",
        onChange: (event) => setCardForm({ ...cardForm, question: event.target.value }),
      }),
      h("textarea", {
        value: cardForm.answer,
        placeholder: "Answer",
        rows: 4,
        onChange: (event) => setCardForm({ ...cardForm, answer: event.target.value }),
      }),
      h("input", {
        value: cardForm.category,
        placeholder: "Category",
        onChange: (event) => setCardForm({ ...cardForm, category: event.target.value }),
      }),
      h(
        "label",
        { className: "check-row" },
        h("input", {
          type: "checkbox",
          checked: cardForm.mastered,
          onChange: (event) => setCardForm({ ...cardForm, mastered: event.target.checked }),
        }),
        h("span", null, "Mastered")
      ),
      h("button", { className: "primary", type: "submit" }, editingId ? "Update Card" : "Save Card"),
      editingId && h("button", { type: "button", onClick: cancelEdit }, "Cancel")
    )
  );
}

function StudyPanel({ currentStudyCard, studyCards, studyIndex, studyRevealed, revealStudy, nextStudyCard, toggleMastered }) {
  return h(
    "section",
    { className: "panel" },
    h("h2", null, "Study Session"),
    !currentStudyCard
      ? h("div", { className: "empty-state compact" }, h("p", null, "No active cards in this view."))
      : h(
          "div",
          { className: "study-card" },
          h("span", null, `${studyIndex + 1}/${studyCards.length}`),
          h("h3", null, currentStudyCard.question),
          studyRevealed && h("p", null, currentStudyCard.answer),
          h(
            "div",
            { className: "card-actions" },
            h("button", { onClick: revealStudy, disabled: studyRevealed }, "Reveal"),
            h("button", { onClick: nextStudyCard }, "Next"),
            h("button", { className: "primary", onClick: () => toggleMastered(currentStudyCard) }, "Mastered")
          )
        )
  );
}

function HistoryPanel({ history, isAdmin, deleteHistory, updateHistory }) {
  return h(
    "section",
    { className: "panel" },
    h("h2", null, isAdmin ? "All Learning History" : "My Learning History"),
    h(
      "div",
      { className: "history-list" },
      history.length
        ? history.map((row) =>
            h(
              "div",
              { key: row.id, className: "history-row" },
              h("div", null, h("strong", null, row.action), h("span", null, row.question || "Deleted card")),
              isAdmin && h("small", null, row.user_email),
              isAdmin &&
                h(
                  "select",
                  { value: row.action, onChange: (event) => updateHistory(row.id, event.target.value) },
                  ["created", "viewed", "revealed", "mastered", "updated", "deleted"].map((action) =>
                    h("option", { key: action, value: action }, action)
                  )
                ),
              isAdmin && h("button", { onClick: () => deleteHistory(row.id) }, "Remove")
            )
          )
        : h("p", { className: "muted" }, "No history yet.")
    )
  );
}

function AdminPanel({ users, updateUser, deleteUser }) {
  return h(
    "section",
    { className: "admin-panel" },
    h("h2", null, "Admin User Management"),
    h(
      "div",
      { className: "user-table" },
      users.map((person) =>
        h(
          "article",
          { key: person.id, className: "user-row" },
          h("input", {
            defaultValue: person.name,
            onBlur: (event) => {
              const name = event.target.value.trim();
              if (name && name !== person.name) updateUser(person, { name });
            },
          }),
          h("span", null, person.email),
          h(
            "select",
            { value: person.role, onChange: (event) => updateUser(person, { role: event.target.value }) },
            h("option", { value: "student" }, "student"),
            h("option", { value: "admin" }, "admin")
          ),
          h(
            "button",
            { onClick: () => updateUser(person, { active: !person.active }) },
            person.active ? "Active" : "Inactive"
          ),
          h("button", { className: "danger", onClick: () => deleteUser(person) }, "Delete")
        )
      )
    )
  );
}

ReactDOM.createRoot(document.getElementById("root")).render(h(App));
