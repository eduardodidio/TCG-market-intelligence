import { useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { Breadcrumb } from "../components/Breadcrumb";

interface ModeCard {
  title: string;
  description: string;
  players: string;
  icon: string;
  to: string;
  color: string;
}

export default function GoldFishHubPage() {
  const navigate = useNavigate();
  const { t } = useTranslation();

  const modes: ModeCard[] = [
    {
      title: t("goldfish.hub.soloTitle", "Solo Goldfish"),
      description: t(
        "goldfish.hub.soloDesc",
        "Practice your deck against an empty board. Draw, play, and test your curve.",
      ),
      players: t("goldfish.hub.soloPlayers", "1 player"),
      icon: "\uD83C\uDFAF",
      to: "/goldfish",
      color: "from-emerald-600 to-emerald-800",
    },
    {
      title: t("goldfish.hub.duelTitle", "Duel (1v1)"),
      description: t(
        "goldfish.hub.duelDesc",
        "Play your deck against an AI opponent. Choose difficulty: basic, intermediate, or expert.",
      ),
      players: t("goldfish.hub.duelPlayers", "2 players"),
      icon: "\u2694\uFE0F",
      to: "/duel",
      color: "from-blue-600 to-blue-800",
    },
    {
      title: t("goldfish.hub.arenaTitle", "Arena (AI vs AI)"),
      description: t(
        "goldfish.hub.arenaDesc",
        "Watch two AI decks battle it out. Full play-by-play and post-game summary.",
      ),
      players: t("goldfish.hub.arenaPlayers", "2 AI players"),
      icon: "\uD83C\uDFDF\uFE0F",
      to: "/arena",
      color: "from-purple-600 to-purple-800",
    },
    {
      title: t("goldfish.hub.multiTitle", "Multiplayer (3-4)"),
      description: t(
        "goldfish.hub.multiDesc",
        "Free-for-all with 3 or 4 AI decks. Elimination order, politics, and chaos.",
      ),
      players: t("goldfish.hub.multiPlayers", "3-4 AI players"),
      icon: "\uD83D\uDC51",
      to: "/multiplayer",
      color: "from-red-600 to-red-800",
    },
  ];

  const quickLinks = [
    {
      label: t("goldfish.hub.leaderboard", "Leaderboard"),
      to: "/goldfish/leaderboard",
      icon: "\uD83C\uDFC6",
    },
    {
      label: t("goldfish.hub.matchups", "Matchup Matrix"),
      to: "/matchups",
      icon: "\uD83D\uDCCA",
    },
    {
      label: t("goldfish.hub.myDecks", "My Decks"),
      to: "/decks",
      icon: "\uD83C\uDCCF",
    },
  ];

  return (
    <div className="max-w-5xl mx-auto px-4 py-6">
      <Breadcrumb items={[{ label: t("nav.goldfish", "GoldFish") }]} />

      <div className="text-center mb-8">
        <h1 className="text-3xl font-bold text-white mb-2">
          {t("goldfish.hub.title", "GoldFish Simulator")}
        </h1>
        <p className="text-gray-400 text-sm max-w-lg mx-auto">
          {t(
            "goldfish.hub.subtitle",
            "Test your EDH decks in solo, duels, arena battles, or multiplayer free-for-all.",
          )}
        </p>
      </div>

      {/* Mode cards grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mb-8">
        {modes.map((mode) => (
          <button
            key={mode.to}
            onClick={() => navigate(mode.to)}
            className={`group relative bg-gradient-to-br ${mode.color} rounded-2xl p-6 text-left transition-all duration-200 hover:scale-[1.02] hover:shadow-xl active:scale-[0.98] focus:outline-none focus:ring-2 focus:ring-cyan-400`}
            data-testid={`mode-card-${mode.to.replace(/\//g, "")}`}
          >
            <div className="flex items-start gap-4">
              <span className="text-4xl" role="img" aria-hidden="true">
                {mode.icon}
              </span>
              <div className="flex-1 min-w-0">
                <h2 className="text-lg font-bold text-white mb-1">
                  {mode.title}
                </h2>
                <p className="text-sm text-white/70 leading-relaxed">
                  {mode.description}
                </p>
                <span className="inline-block mt-3 px-2.5 py-0.5 bg-white/20 rounded-full text-xs font-medium text-white/90">
                  {mode.players}
                </span>
              </div>
            </div>
            <div className="absolute top-4 right-4 text-white/30 group-hover:text-white/60 transition-colors">
              <svg
                className="h-5 w-5"
                fill="none"
                viewBox="0 0 24 24"
                stroke="currentColor"
                strokeWidth={2}
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  d="M13.5 4.5L21 12m0 0l-7.5 7.5M21 12H3"
                />
              </svg>
            </div>
          </button>
        ))}
      </div>

      {/* Quick links */}
      <div className="flex flex-wrap justify-center gap-3">
        {quickLinks.map((link) => (
          <button
            key={link.to}
            onClick={() => navigate(link.to)}
            className="flex items-center gap-2 px-4 py-2 bg-gray-800 hover:bg-gray-700 border border-gray-700 rounded-lg text-sm text-gray-300 hover:text-white transition-colors"
          >
            <span>{link.icon}</span>
            {link.label}
          </button>
        ))}
      </div>
    </div>
  );
}
