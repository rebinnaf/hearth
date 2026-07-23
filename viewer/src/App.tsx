import { Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import Browse from "./pages/Browse";
import Home from "./pages/Home";
import Stats from "./pages/Stats";

export default function App() {
  return (
    <Layout>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/browse" element={<Browse />} />
        <Route path="/stats" element={<Stats />} />
      </Routes>
    </Layout>
  );
}
