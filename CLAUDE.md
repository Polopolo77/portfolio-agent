# Portfolio AI Agent

## Contexte
Portfolio de Paul-Émile Chenal (24 ans), expert IA / Claude Code. Ce projet montre que je sais construire un agent IA from scratch (pas de LangChain) avec tool-calling, error recovery en 5 couches, et mémoire persistante. Destiné aux candidatures chez ExplorIA et autres entreprises IA.

## But
Agent "Research Assistant" autonome qui peut chercher sur le web (DuckDuckGo gratuit), lire des fichiers, exécuter du code Python, et produire des rapports. Architecture ReAct loop codée à la main.

## Contraintes
- Pas de LangChain, pas de LangGraph — tout from scratch
- DuckDuckGo pour la recherche (gratuit, pas de clé)
- SQLite pour la mémoire
- Backend Python FastAPI + Dashboard Next.js 16
- Recovery : retry → fallback → circuit breaker → validator → human-in-the-loop

## Déploiement
Dashboard Next.js sur Vercel (`vercel --prod --yes`). Backend Python en local (instructions Docker dans README).

---

## Environnement de build (pour la routine de nuit)
- Clés API dans `.env` / `.env.local` : `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`.
- Vercel CLI installé et authentifié (`paulemilechenal-2401`).
- **Structure du repo** : `backend/` (FastAPI Python) + `dashboard/` (Next.js 16). Seul `dashboard/` est déployé sur Vercel.
- Le dashboard Next.js doit fonctionner en démo **sans backend** (mode mock/replay des traces d'agent stockées dans le repo) pour que le lien Vercel soit utilisable sans serveur Python.
- Modèle agent : `claude-sonnet-4-6` (raisonnement/tool-calling) avec fallback `claude-haiku-4-5` puis OpenRouter.
- Build piloté par `prompt.md`. Logge dans `build.log`.
