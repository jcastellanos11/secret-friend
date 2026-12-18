import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import i18next from "i18next";
import { getHealth } from "./api";
import { resources } from "./messages";
import "./style.css";

await i18next.init({ resources, lng: "en", fallbackLng: "en" });

const colors = {
  checking: "bg-amber-400",
  ok: "bg-emerald-500",
  error: "bg-rose-500",
};

function App() {
  const [language, setLanguage] = useState(i18next.language);
  const [status, setStatus] = useState<keyof typeof colors>("checking");
  const t = i18next.getFixedT(language);

  useEffect(() => {
    document.documentElement.lang = language;
    document.title = i18next.t("title", { lng: language });
  }, [language]);

  async function check() {
    setStatus("checking");
    try {
      const health = await getHealth();
      setStatus(health.status);
    } catch {
      setStatus("error");
    }
  }

  useEffect(() => { void check(); }, []);

  return (
    <main className="grid min-h-dvh place-items-center bg-orange-50 p-4 text-slate-900">
      <section className="w-full max-w-md rounded-3xl bg-white p-6 shadow-lg sm:p-10">
        <div role="group" aria-label={t("language")} className="flex flex-wrap gap-2">
          {Object.keys(resources).map(code => (
            <button key={code} lang={code} aria-pressed={language === code}
              className="min-h-11 min-w-14 rounded-full bg-slate-100 font-medium aria-pressed:bg-slate-900 aria-pressed:text-white"
              onClick={() => setLanguage(code)}>
              {code.toUpperCase()}
            </button>
          ))}
        </div>
        <h1 className="mt-10 text-3xl font-bold tracking-tight">{t("title")}</h1>
        <p role="status" className="mt-4 flex items-center gap-3">
          <span className={`size-3 rounded-full ${colors[status]}`} />
          {t(status)}
        </p>
        <button disabled={status === "checking"} onClick={check}
          className="mt-8 min-h-12 w-full rounded-xl bg-teal-800 px-4 font-semibold text-white disabled:opacity-60">
          {t("retry")}
        </button>
      </section>
    </main>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
