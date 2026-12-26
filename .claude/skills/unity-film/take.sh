#!/bin/sh
# take.sh <video folder, from the repo root> "<shots, or all; with ? for stills>" [lines to show]
# Films the shots of its field.cs in the Unity that is open and playing, with guard.cs watching. Writes what the guard says to clips/field/motion.txt, which make.py reads.
# FILM_HEAD: the file with the game's Film class (tools/film in the game repo makes it). FILM_CLEAN: optional, C# that runs first.
K=$(cd "$(dirname "$0")" && pwd); cd "$K/../../.." || exit 1; D=$1; J=$PWD/$D/.joined.cs; ROOT=$(cygpath -m "$PWD")
HEAD=${FILM_HEAD:-out/live/parodies/film-head.cs}; [ -f "$HEAD" ] || { echo "no Film class at $HEAD"; exit 1; }; [ -f "$D/field.cs" ] || { echo "no $D/field.cs"; exit 1; }
{ cat "$HEAD" "$K/guard.cs"; [ -n "$FILM_CLEAN" ] && cat "$FILM_CLEAN"; echo "var asked = \"$2\"; var film = new Film(\"$ROOT/$D/clips/field\"); Guard.Start(() => film.Log.Count(l => l.Contains(\", waiting \"))); async Task<string> Filmed() {"; cat "$D/field.cs"; cat <<C
}
string told; try { told = await Filmed(); } finally { Guard.Stop(); }
var takes = film.Log.Where(l => l.Contains(", waiting ")).Select(l => l.Split(':')[0]).ToList(); var motion = Guard.Report(takes);
if (!asked.Contains("?")) { var file = "$ROOT/$D/clips/field/motion.txt"; var kept = File.Exists(file) ? File.ReadAllLines(file).Where(l => !takes.Contains(l.Split(new[] { "  " }, StringSplitOptions.None)[0])).ToList() : new List<string>(); File.WriteAllLines(file, kept.Concat(motion)); }
return told + "\n--- how things move\n" + string.Join("\n", motion);
C
} > "$J"
unity command script eval --file "$(cygpath -m "$J")" --timeout 400 --project-path "${GAME:-B:/GameDev/game-muck-in}" 2>&1 | grep -v "warning:" | tail -"${3:-40}"
