import { StrictMode, useState } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Link, Route, Routes, useParams } from "react-router";
import "./styles.css";
import en from "../../../data/knowledge/policies.en.json";
import ja from "../../../data/knowledge/policies.ja.json";

const passages = { en, ja } as const;

function Counter() {
  const [count, setCount] = useState(0);
  return <button id="counter" onClick={() => setCount(count + 1)}>Clicked {count}</button>;
}

function Home() {
  return (
    <main>
      <h1>Home</h1>
      <Counter />
      <img src="/logo.png" alt="Logo" width={64} height={64} />
      <p><Link to="/sources/en/damage/">Damage policy</Link></p>
      <p><Link to="/about/">About</Link></p>
    </main>
  );
}

function Source() {
  const { lang = "en", topic } = useParams();
  const passage = passages[lang as "en" | "ja"].find((p) => p.topic_id === topic);
  return <main><h1>{passage?.title ?? "Not found"}</h1><p>{passage?.body}</p></main>;
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/about/" element={<main><h1>About</h1></main>} />
        <Route path="/sources/:lang/:topic/" element={<Source />} />
      </Routes>
    </BrowserRouter>
  </StrictMode>,
);
