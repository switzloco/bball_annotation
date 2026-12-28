import { useState } from 'react';
import { BarChart3, Check, MessageCircle, RotateCcw, Share2, Trophy, X } from 'lucide-react';
import type { GameTelemetry3D, PlayerMatchStat, RosterPlayer, RulesMode, VenueTheme } from '../engine3d/types';
import { PlayerAvatar } from './PlayerAvatar';

interface MatchEndModal3DProps {
  telemetry: GameTelemetry3D;
  opponentName: string;
  opponentShortName: string;
  venueTheme: VenueTheme;
  rulesMode: RulesMode;
  roster: RosterPlayer[];
  shareUrl: string;
  isGameOver: boolean;
  onClose?: () => void;
  onRematch: () => void;
}

export function formatShareText(
  telemetry: GameTelemetry3D,
  opponentName: string,
  venueTheme: VenueTheme,
  rulesMode: RulesMode,
  shareUrl: string
): string {
  const venueLabel = venueTheme === 'campbell_park' ? 'Campbell Park Outdoor' : 'Majestic 2K Arena';
  const rulesLabel = rulesMode === 'park_1_2' ? '1s & 2s' : '2s & 3s';
  const mvp = telemetry.mvpStat;
  const header = telemetry.winnerSide
    ? telemetry.winnerSide === 'home'
      ? `🏆 ${telemetry.homeTeamName} beat ${opponentName} ${telemetry.offenseScore}–${telemetry.defenseScore} at ${venueLabel}!`
      : `🔥 ${opponentName} edged ${telemetry.homeTeamName} ${telemetry.defenseScore}–${telemetry.offenseScore} at ${venueLabel}!`
    : `🏀 Campbell Park 3D Run: ${telemetry.homeTeamName} ${telemetry.offenseScore}–${telemetry.defenseScore} ${opponentName} (${rulesLabel})`;

  const lines = [header];
  if (mvp) {
    lines.push(
      `⭐ Player of the Game: #${mvp.jersey} ${mvp.shortName} — ${mvp.pts} PTS (${mvp.fgm}/${mvp.fga} FG), ${mvp.reb} REB, ${mvp.ast} AST${mvp.stl + mvp.blk > 0 ? `, ${mvp.stl} STL/${mvp.blk} BLK` : ''}`
    );
  }
  lines.push(`Merry Christmas — run it back on your phone 👇`);
  lines.push(shareUrl);
  return lines.join('\n');
}

function StatTable({ stats, label, rulesMode }: { stats: PlayerMatchStat[]; label: string; rulesMode: RulesMode }) {
  const deepCol = rulesMode === 'park_1_2' ? '2PT' : '3PT';
  return (
    <div>
      <div className="mb-1 text-[10px] font-bold uppercase tracking-wider text-slate-400">{label}</div>
      <table className="w-full text-left font-mono-num text-[11px]">
        <thead>
          <tr className="border-b border-slate-800 text-[9px] text-slate-500">
            <th className="py-1 font-sans">PLAYER</th>
            <th className="py-1 text-right">PTS</th>
            <th className="py-1 text-right">FG</th>
            <th className="py-1 text-right">{deepCol}</th>
            <th className="py-1 text-right">AST</th>
            <th className="py-1 text-right">REB</th>
            <th className="py-1 text-right">D</th>
            <th className="py-1 text-right">PF</th>
          </tr>
        </thead>
        <tbody>
          {stats.map((s) => (
            <tr key={s.playerId} className="border-b border-slate-800/50 text-slate-200">
              <td className="py-1 font-sans text-xs font-semibold">
                <span className="mr-1 font-mono-num text-[9px] text-amber-300">#{s.jersey}</span>
                {s.shortName}
              </td>
              <td className="py-1 text-right font-extrabold text-white">{s.pts}</td>
              <td className="py-1 text-right text-slate-300">{s.fgm}/{s.fga}</td>
              <td className="py-1 text-right text-sky-300">{s.deepFgm}/{s.deepFga}</td>
              <td className="py-1 text-right text-emerald-300">{s.ast}</td>
              <td className="py-1 text-right text-slate-300">{s.reb}</td>
              <td className="py-1 text-right text-cyan-300">{s.stl + s.blk}</td>
              <td className={`py-1 text-right ${s.pf > 0 ? 'font-bold text-orange-300' : 'text-slate-500'}`}>
                {s.pf}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function MatchEndModal3D({
  telemetry,
  opponentName,
  opponentShortName,
  venueTheme,
  rulesMode,
  roster,
  shareUrl,
  isGameOver,
  onClose,
  onRematch,
}: MatchEndModal3DProps) {
  const [teamTab, setTeamTab] = useState<'home' | 'away'>('home');
  const [copied, setCopied] = useState(false);

  const shareText = formatShareText(telemetry, opponentName, venueTheme, rulesMode, shareUrl);
  const waHref = `https://api.whatsapp.com/send?text=${encodeURIComponent(shareText)}`;

  const mvpRoster = telemetry.mvpStat
    ? roster.find((p) => p.shortName === telemetry.mvpStat?.shortName && p.jersey === telemetry.mvpStat?.jersey) ??
      roster.find((p) => p.shortName === telemetry.mvpStat?.shortName)
    : undefined;

  const handleNativeShare = async () => {
    try {
      if (typeof navigator !== 'undefined' && navigator.share) {
        await navigator.share({
          title: 'Campbell Park 3D',
          text: shareText,
        });
        return;
      }
    } catch {
      // User dismissed share sheet or API unsupported -> fallback to clipboard
    }
    try {
      await navigator.clipboard.writeText(shareText);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // ignore
    }
  };

  const won = telemetry.winnerSide === 'home';

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-3 backdrop-blur-sm">
      <div className="flex max-h-[90dvh] w-full max-w-md flex-col overflow-hidden rounded-2xl border border-slate-700/90 bg-[#0d1628] shadow-2xl">
        {/* Banner */}
        <div
          className={`relative px-4 py-3 text-center ${
            isGameOver
              ? won
                ? 'bg-gradient-to-r from-emerald-800/90 via-teal-700/90 to-emerald-800/90'
                : 'bg-gradient-to-r from-rose-900/90 via-red-800/90 to-rose-900/90'
              : 'bg-slate-900'
          }`}
        >
          {onClose && !isGameOver && (
            <button
              onClick={onClose}
              className="absolute right-2.5 top-2.5 rounded-full bg-slate-950/50 p-1 text-slate-300 hover:text-white"
              aria-label="Close box score"
            >
              <X className="h-4 w-4" />
            </button>
          )}
          <div className="flex items-center justify-center gap-1.5 font-display text-lg font-extrabold tracking-wide text-white">
            {isGameOver ? <Trophy className="h-5 w-5 text-amber-300" /> : <BarChart3 className="h-5 w-5 text-emerald-300" />}
            <span>
              {isGameOver
                ? won
                  ? `${telemetry.homeTeamName.toUpperCase()} WINS!`
                  : `${opponentName.toUpperCase()} WINS!`
                : 'LIVE BOX SCORE'}
            </span>
          </div>
          <div className="mt-1 flex items-center justify-center gap-3 font-mono-num text-2xl font-extrabold text-white">
            <span>{telemetry.offenseScore}</span>
            <span className="text-sm text-slate-300">–</span>
            <span>{telemetry.defenseScore}</span>
          </div>
          <div className="mt-0.5 text-[11px] font-medium text-amber-100/90">
            {isGameOver && telemetry.walkOffText
              ? telemetry.walkOffText
              : `${venueTheme === 'campbell_park' ? '☀️ Campbell Park Outdoor' : '🏟️ Majestic 2K Arena'} • ${rulesMode === 'park_1_2' ? '1s & 2s' : '2s & 3s'}`}
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-3.5">
          {/* Player of the Game */}
          {telemetry.mvpStat && (
            <div className="mb-3 flex items-center gap-3 rounded-xl border border-amber-400/40 bg-amber-500/10 p-2.5">
              {mvpRoster && <PlayerAvatar player={mvpRoster} size={42} showOvrBadge showHandBadge />}
              <div className="min-w-0 flex-1">
                <div className="text-[9px] font-extrabold uppercase tracking-wider text-amber-300">
                  {isGameOver ? 'Player of the Game' : 'Current Leader'}
                </div>
                <div className="truncate font-display text-base font-extrabold text-white">
                  #{telemetry.mvpStat.jersey} {telemetry.mvpStat.shortName}
                </div>
                <div className="font-mono-num text-[11px] text-slate-200">
                  {telemetry.mvpStat.pts} PTS · {telemetry.mvpStat.fgm}/{telemetry.mvpStat.fga} FG · {telemetry.mvpStat.reb} REB · {telemetry.mvpStat.ast} AST
                </div>
              </div>
            </div>
          )}

          {/* Team Box Score Tabs */}
          <div className="mb-2 flex gap-1 rounded-lg border border-slate-800 bg-slate-950 p-0.5">
            <button
              onClick={() => setTeamTab('home')}
              className={`flex-1 rounded-md py-1 text-xs font-bold transition ${
                teamTab === 'home' ? 'bg-emerald-600 text-white' : 'text-slate-400'
              }`}
            >
              {telemetry.homeTeamName} ({telemetry.offenseScore})
            </button>
            <button
              onClick={() => setTeamTab('away')}
              className={`flex-1 rounded-md py-1 text-xs font-bold transition ${
                teamTab === 'away' ? 'bg-blue-600 text-white' : 'text-slate-400'
              }`}
            >
              {opponentShortName} ({telemetry.defenseScore})
            </button>
          </div>

          <StatTable
            stats={teamTab === 'home' ? telemetry.homeStats : telemetry.awayStats}
            label={teamTab === 'home' ? telemetry.homeTeamName : opponentName}
            rulesMode={rulesMode}
          />
        </div>

        {/* Share & Rematch Footer */}
        <div className="grid grid-cols-2 gap-2 border-t border-slate-800 bg-slate-950/90 p-3">
          <button
            onClick={handleNativeShare}
            className="flex items-center justify-center gap-1.5 rounded-xl bg-sky-600 px-3 py-2.5 text-xs font-extrabold text-white active:scale-95"
          >
            {copied ? <Check className="h-4 w-4" /> : <Share2 className="h-4 w-4" />}
            <span>{copied ? 'Copied!' : 'Text / Share'}</span>
          </button>
          <a
            href={waHref}
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center justify-center gap-1.5 rounded-xl bg-emerald-600 px-3 py-2.5 text-xs font-extrabold text-white active:scale-95"
          >
            <MessageCircle className="h-4 w-4" />
            <span>WhatsApp</span>
          </a>
          <button
            onClick={onRematch}
            className="col-span-2 flex items-center justify-center gap-1.5 rounded-xl border border-amber-400/60 bg-amber-500/20 px-3 py-2 text-xs font-extrabold text-amber-200 active:scale-95"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            <span>{isGameOver ? 'Run It Back (Rematch)' : 'Restart Game'}</span>
          </button>
        </div>
      </div>
    </div>
  );
}
