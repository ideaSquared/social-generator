/// <summary>Watches everything that moves in every take, and says what is wrong: SIDEWAYS, STARTS TURNING, JUMPS, STUTTERS, GREY. take.sh joins it to every field.cs, so no shot has to ask for it.
/// It measures where a thing is against where it was one frame before, and that against where its nose points. A take is on while Film holds the frame rate; two takes with nothing between them are told apart by the count of takes done.</summary>
public static class Guard
{
    private sealed class Track { public string Name; public bool Drives, Flies; public Renderer Skin; public int Grey; public float Near = 999f; public readonly List<(Vector3 at, float yaw, bool seen)> Frames = new List<(Vector3, float, bool)>(); }
    private const int LeadIn = 10;          // Film runs ten frames before it records
    private static Dictionary<Transform, Track> _now;
    private static readonly List<Dictionary<Transform, Track>> Takes = new List<Dictionary<Transform, Track>>();
    private static int _frame = -1, _count, _done;
    private static Func<int> _takesDone;
    private static Camera _eye;
    private static readonly MaterialPropertyBlock Block = new MaterialPropertyBlock();

    public static void Start(Func<int> takesDone) { Takes.Clear(); _now = null; _frame = -1; _takesDone = takesDone; _done = 0; UnityEngine.Rendering.RenderPipelineManager.beginContextRendering += Look; }
    public static void Stop() { UnityEngine.Rendering.RenderPipelineManager.beginContextRendering -= Look; _now = null; }

    private static IEnumerable<(Transform, string, bool, bool)> Movers()
    {
        foreach (MuckIn.Simulation.RobotKind kind in Enum.GetValues(typeof(MuckIn.Simulation.RobotKind)))
            for (var i = 0; i < 12; i++) { Transform t = null; try { t = RobotsView.Of(kind, i); } catch (Exception) { } if (t != null) yield return (t, $"{kind} {i + 1}", true, kind.ToString().Contains("Drone")); }
        foreach (var v in Object.FindObjectsByType<Vehicle>()) yield return (v.transform, v.name.Replace("(Clone)", ""), true, false);
        foreach (var c in Object.FindObjectsByType<CharacterModel>()) if (c.GetComponentInParent<Vehicle>() == null) yield return (c.transform, "person " + (c.transform.parent != null ? c.transform.parent.name : c.name), false, false);
    }

    private static void Look(UnityEngine.Rendering.ScriptableRenderContext _, List<Camera> __)
    {
        if (Time.captureFramerate == 0) { _now = null; return; }
        if (_frame == Time.frameCount) return;
        _frame = Time.frameCount;
        var done = _takesDone(); if (done != _done) { _done = done; _now = null; }
        if (_now == null)
        {
            _now = new Dictionary<Transform, Track>(); _count = 0; Takes.Add(_now);
            foreach (var (t, name, drives, flies) in Movers()) _now[t] = new Track { Name = name, Drives = drives, Flies = flies, Skin = drives ? null : t.GetComponentInChildren<Renderer>() };
            var eye = GameObject.Find("Film tall"); _eye = eye == null ? null : eye.GetComponent<Camera>();
        }

        if (_count++ < LeadIn) return;
        foreach (var (t, track) in _now)
        {
            if (t == null) continue;
            var p = _eye == null ? Vector3.zero : _eye.WorldToViewportPoint(t.position + Vector3.up * .5f);
            var seen = _eye != null && t.gameObject.activeInHierarchy && p.z > 0f && p.z < 70f && p.x > -.05f && p.x < 1.05f && p.y > -.05f && p.y < 1.05f; track.Frames.Add((t.position, t.eulerAngles.y, seen));
            if (seen && track.Skin != null) { track.Skin.GetPropertyBlock(Block); var c = Block.GetColor("_BaseColor"); if (c.a > 0f && c.r < .75f && Mathf.Abs(c.r - c.b) < .02f) { track.Grey++; track.Near = Mathf.Min(track.Near, p.z); } }
        }
    }

    /// <summary>One line for each fault, or "fine", for each take. names: the takes in the order they were filmed.</summary>
    public static List<string> Report(IList<string> names)
    {
        var said = new List<string>(); if (Takes.Count != names.Count) said.Add($"{(names.Count > 0 ? names[0] : "all")}  NOT WATCHED: {names.Count} takes filmed but {Takes.Count} watched, so the names below may be wrong");
        for (var k = 0; k < Takes.Count; k++)
        {
            var take = k < names.Count ? names[k] : "take " + (k + 1); var faults = new List<string>(); var watched = 0;
            foreach (var track in Takes[k].Values)
            {
                var f = track.Frames; if (f.Count < 6 || !f.Any(x => x.seen)) continue;
                watched++;
                if (track.Grey > 0 && track.Near < 40f) faults.Add($"{take}  GREY: {track.Name} is greyed out for {track.Grey / 60f:0.0} s, {track.Near:0} m from the camera. The game does that to a worker with nothing to do");
                int side = 0, longest = 0, worstAt = 0; float worst = 0f; var moving = new bool[f.Count];
                for (var i = 1; i < f.Count; i++)
                {
                    var step = f[i].at - f[i - 1].at; step.y = 0f; var speed = step.magnitude * 60f; moving[i] = speed > .25f;
                    if (!f[i].seen) { side = 0; continue; }
                    if (speed > 18f) { faults.Add($"{take}  JUMPS: {track.Name} moves {step.magnitude:0.0} m in one frame, at {i / 60f:0.00} s"); side = 0; continue; }
                    // Backwards is driving too, so 0 to 90 degrees. A drone may slide from lane to lane.
                    var off = moving[i] && !track.Flies ? Mathf.Abs(Mathf.DeltaAngle(Mathf.Atan2(step.x, step.z) * Mathf.Rad2Deg, f[i].yaw)) : 0f; if (track.Drives && off > 90f) off = 180f - off;
                    if (off > 20f) { side++; if (side > longest) { longest = side; worstAt = i; } worst = Mathf.Max(worst, off); } else side = 0;
                }

                if (longest >= 12) faults.Add($"{take}  SIDEWAYS: {track.Name} moves up to {worst:0} degrees away from where it points, for {longest / 60f:0.0} s until {worstAt / 60f:0.00} s");
                var spun = Mathf.Abs(Mathf.DeltaAngle(f[0].yaw, f[Mathf.Min(9, f.Count - 1)].yaw));
                if (track.Drives && f[0].seen && spun > 6f) faults.Add($"{take}  STARTS TURNING: {track.Name} is still swinging round when the shot begins ({spun:0} degrees in the first 0.15 s)");
                // On the move for less than half a second between two rests: one step on the spot.
                for (int i = 1, from = -1; i < f.Count; i++)
                {
                    if (moving[i] && from < 0) from = i;
                    if (moving[i] || from < 0) continue;
                    if (i - from < 30 && f[i].seen) faults.Add($"{take}  STUTTERS: {track.Name} starts and stops within {(i - from) / 60f:0.00} s, at {from / 60f:0.00} s");
                    from = -1;
                }
            }

            said.AddRange(faults.Count > 0 ? faults : new List<string> { $"{take}  fine: {watched} moving things watched" });
        }

        return said;
    }

    /// <summary>Drives a robot straight between its At and To. The game plans a bent way near a field's edge, and the robot points along that. Call it after At and To are set, then give it time to turn.</summary>
    public static void Straight(MuckIn.Simulation.RobotKind kind, int index, MuckIn.Simulation.RobotState robot, float metres)
    {
        const BindingFlags any = BindingFlags.NonPublic | BindingFlags.Public | BindingFlags.Static | BindingFlags.Instance;
        var body = typeof(RobotsView).GetMethod("Find", any).Invoke(null, new object[] { kind, index }); var type = body.GetType();
        type.GetField("Way", any).SetValue(body, new[] { robot.At, robot.To }); type.GetField("Length", any).SetValue(body, metres);
        var pace = type.GetField("Pace", any).GetValue(body); pace.GetType().GetMethod("Reset").Invoke(pace, null);
    }
}
