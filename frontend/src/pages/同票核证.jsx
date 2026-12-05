import React, { useEffect, useState } from "react";
import { api } from "../api.js";

export default function 同票核证() {
  const [核, set核] = useState(null);   // 析核对
  const [票, set票] = useState([]);     // 命中账
  const [证, set证] = useState([]);     // 核证条
  const [验, set验] = useState(null);   // 点验结果
  const [错, set错] = useState("");

  // 析核对页与命中账页同批刷新后，再挂同票核证模块：三路口径同批拉取
  const 刷 = () => {
    set错("");
    Promise.all([
      api("/api/析核对"),
      api("/api/列表/命中账"),
      api("/api/同票核证/列表"),
    ])
      .then(([k, p, z]) => { set核(k); set票(p); set证(z); })
      .catch((e) => set错(e.message));
  };
  useEffect(() => { 刷(); }, []);

  const 灌种 = async () => {
    set错("");
    try { await api("/api/同票核证/灌种", { method: "POST", body: "{}" }); 刷(); }
    catch (e) { set错(e.message); }
  };
  const 提交 = async (票号) => {
    set错(""); set验(null);
    try {
      const r = await api("/api/同票核证/核对提交", { method: "POST", body: JSON.stringify({ 票号 }) });
      if (!r.ok) set错(`${r.错码}：${r.原因}`);
      刷();
    } catch (e) { set错(e.message); }
  };
  const 点验 = async (票号) => {
    set错("");
    try { set验(await api(`/api/同票核证/点验/${encodeURIComponent(票号)}`)); }
    catch (e) { set错(e.message); }
  };

  return (
    <div className="卡">
      <h2>同票核证</h2>
      <div className="行">
        <button className="珀" onClick={刷}>同批刷新</button>
        <button className="次" onClick={灌种}>灌种两袋</button>
      </div>
      {错 && <div className="错">{错}</div>}
      {核 && <p>析核对位：<b>{核.核对位}</b></p>}

      <h3>命中票</h3>
      <table>
        <thead>
          <tr><th>票号</th><th>名键</th><th>摘要指纹</th><th>命中态</th><th>操作</th></tr>
        </thead>
        <tbody>
          {票.map((r) => (
            <tr key={r.账号}>
              <td>{r.账号}</td>
              <td>{r.名键}</td>
              <td>{r.摘要指纹 == null ? "—" : String(r.摘要指纹)}</td>
              <td>{r.命中态}</td>
              <td>
                <button className="珀" onClick={() => 提交(r.账号)}>核对提交</button>{" "}
                <button className="次" onClick={() => 点验(r.账号)}>点验</button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      {验 && (
        <ul className="徽">
          <li><b>{验.核对位}</b><span>核对位</span></li>
          <li><b>{验.票号}</b><span>票号</span></li>
          <li><b>{验.名键}</b><span>名键</span></li>
          <li><b>{验.摘要指纹 || "—"}</b><span>摘要指纹</span></li>
          <li><b>{验.证号 || "无证"}</b><span>同核号</span></li>
          <li><b>{验.旁听?.正格摘要 || "—"}</b><span>正格摘要·旁听</span></li>
          <li><b>{验.旁听?.权威摘要 || "—"}</b><span>权威摘要·旁听</span></li>
        </ul>
      )}
      {验?.破 && <div className="错">{验.破.错码}：{验.破.原因}</div>}

      <h3>核证条</h3>
      <table>
        <thead>
          <tr><th>证号</th><th>票号</th><th>名键</th><th>摘要指纹</th><th>挂侧</th></tr>
        </thead>
        <tbody>
          {证.map((z) => (
            <tr key={z.证号}>
              <td>{z.证号}</td>
              <td>{z.票号}</td>
              <td>{z.名键}</td>
              <td>{z.摘要指纹}</td>
              <td>{z.挂侧}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
