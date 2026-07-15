import DatasetList from "./dataset-list";

export default function Home() {
  return (
    <main>
      <div className="hero">
        <h1>
          Photorealistic robot manipulation data, <em>generated on demand</em>
        </h1>
        <p>
          Domain-randomized Franka cup-grasp episodes rendered with RTX path tracing in
          Isaac Sim, exported LeRobot-v3-native, with every randomization parameter
          recorded per episode — filter by the world, not just the outcome.
        </p>
        <div className="hero-actions">
          <a className="btn primary" href="/browse">
            Browse episodes
          </a>
          <a className="btn" href="#dataset-card">
            Dataset card
          </a>
        </div>
        <div className="code-teaser">
          <span className="cm"># scenario-as-code — the API these datasets are generated with</span>
          {"\n"}scene = <span className="fn">hearth.scene</span>(<span className="st">&quot;tabletop&quot;</span>)
          {"\n"}scene.<span className="fn">spawn</span>(<span className="st">&quot;mug&quot;</span>, scale=(<span>0.55</span>, <span>0.72</span>), mass_kg=(<span>0.2</span>, <span>0.5</span>))
          {"\n"}scene.<span className="fn">randomize</span>(lighting=..., textures=..., cameras=<span>2</span>)
          {"\n"}scene.<span className="fn">generate</span>(episodes=<span>5_000</span>, failures=<span>0.3</span>, format=<span className="st">&quot;lerobot&quot;</span>)
        </div>
      </div>

      <div className="stat-row">
        <div className="stat">
          <div className="v">5,100</div>
          <div className="k">episodes generated</div>
        </div>
        <div className="stat">
          <div className="v">2.04 M</div>
          <div className="k">frames @ 50 fps</div>
        </div>
        <div className="stat">
          <div className="v">35%</div>
          <div className="k">labeled failures (injected)</div>
        </div>
        <div className="stat">
          <div className="v">$1.40</div>
          <div className="k">per 1,000 episodes</div>
        </div>
        <div className="stat">
          <div className="v">1,390</div>
          <div className="k">frames/s decode</div>
        </div>
      </div>

      <DatasetList />

      <section className="card" id="dataset-card">
        <h2>Dataset card — hearth-lift-cup</h2>
        <table>
          <tbody>
            <tr>
              <th>Task</th>
              <td>
                <code>pick up the cup and lift it</code> — scripted expert with privileged
                state; observations are strictly non-privileged (pixels + proprioception)
              </td>
            </tr>
            <tr>
              <th>Format</th>
              <td>
                LeRobotDataset v3 (chunked parquet + per-camera MP4, SVT-AV1), written via
                the <code>lerobot</code> creation API
              </td>
            </tr>
            <tr>
              <th>Observations</th>
              <td>
                2× RGB 256×256 @ 50 fps (<code>cam_front</code>, <code>cam_side</code>) ·{" "}
                <code>observation.state</code> (16,): 7 joints + 2 fingers + EE pose
              </td>
            </tr>
            <tr>
              <th>Actions</th>
              <td>
                <code>action</code> (8,): absolute EE pose (pos + quat) + gripper — IK-Abs,
                obs/action alignment verified per release on two causal witnesses
              </td>
            </tr>
            <tr>
              <th>Per-episode metadata</th>
              <td>
                <code>params.parquet</code> keyed by <code>episode_index</code>: success
                label, failure mode + injection params, and the full randomization record
                (cup pose/scale/mass/color, friction, table texture, lighting, camera poses)
              </td>
            </tr>
            <tr>
              <th>Randomization</th>
              <td>
                10 axes, all sampled per episode and all recorded — spawn ±10×±25 cm, yaw
                360°, scale 0.55–0.72, mass 0.2–0.5 kg, friction 0.5–1.3, 8 table
                materials, light 5–80 klm / 3000–7500 K, camera jitter ±3 cm ±3°
              </td>
            </tr>
            <tr>
              <th>Failures</th>
              <td>
                kept and labeled, never filtered: natural (~1%) + injected offset-grasp /
                early-release / shallow-descend with per-episode injection parameters
              </td>
            </tr>
            <tr>
              <th>Verification</th>
              <td>
                exhaustive packet scan (zero errors) · full DataLoader passes @ 1,390
                frames/s · pixel QA in LeRobot&apos;s own visualizer
              </td>
            </tr>
            <tr>
              <th>Generation economics</th>
              <td>
                1,302 eps/hr recorded (zero recording tax) · ≈$1.40 / 1,000 episodes on a
                single A10 — cost scales with GPU-hours, not human-hours
              </td>
            </tr>
          </tbody>
        </table>
      </section>
    </main>
  );
}
