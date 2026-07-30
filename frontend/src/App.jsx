import DashboardPage from "./pages/DashboardPage.jsx";

export default function App() {
  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="topbar-brand">
          <div className="cat-logo">CAT</div>
          <div>
            <p className="eyebrow">Smart Rental Tracking</p>
            <h1>Asset Dashboard</h1>
          </div>
        </div>
        <div className="topbar-meta">
          <span className="pill">Fleet Control</span>
        </div>
      </header>
      <main>
        <DashboardPage />
      </main>
    </div>
  );
}
