import type en from './en';

export default {
  home: 'Accueil',
  project: 'Projet',
  media: 'Médias',
  studio: 'Studio d’analyse',
  analytics: 'Statistiques',
  risk: 'Évaluation des risques',
  map: 'Carte spatiale',
  recommendations: 'Recommandations',
  models: 'Laboratoire de modèles',
  settings: 'Paramètres',
  workspace: 'Espace de travail',
  collapse: 'Réduire la navigation',
  expand: 'Développer la navigation',
  title: 'Espace d’étude de la sécurité routière',
  tagline: 'Intelligence spatiale pour des routes plus sûres',
  context: 'Espace de recherche local',
  heroText:
    'Préparez vos observations, étudiez les abords des écoles et suivez les données qui motivent les priorités d’aménagement.',
  workflow: 'Parcours de recherche',
  engine: 'Moteur local',
  projectStep: 'Projets et zones d’étude',
  mediaStep: 'Médias d’observation',
  modelsStep: 'Modèles et expériences',
  projectEmpty:
    'Le stockage des projets et les zones d’étude autour des écoles sont prévus pour une prochaine étape.',
  mediaEmpty:
    'L’import d’images et de vidéos est prévu. Conservez les observations originales dans un stockage local protégé.',
  studioEmpty:
    'Les tâches de détection, de suivi et de segmentation s’afficheront ici après leur intégration.',
  analyticsEmpty:
    'Les comptages, trajectoires et synthèses d’observation s’afficheront après l’intégration de l’analyse.',
  riskEmpty:
    'Les priorités relatives d’intervention et la qualité des observations s’afficheront après la préparation des données et des méthodes.',
  mapEmpty:
    'Les routes étudiées et les écoles confirmées s’afficheront après l’intégration de l’acquisition géographique.',
  recommendationsEmpty:
    'Les recommandations d’aménagement nécessitent des observations documentées.',
  modelsEmpty:
    'Aucun modèle n’est encore admissible en production. Les entraînements et validations indépendantes s’afficheront ici.',
  planned: 'Prévu',
  checking: 'Connexion en cours',
  connected: 'Connecté',
  unavailable: 'Indisponible',
  retry: 'Vérifier à nouveau',
  version: 'Version du moteur',
  capabilitiesLoading: 'Lecture des capacités du système…',
  capabilitiesFailed: 'Le moteur est connecté, mais la vérification du système n’a pas abouti.',
  os: 'Système',
  python: 'Python',
  cpu: 'Processeurs logiques',
  memory: 'Mémoire disponible',
  memoryValue: '{{available}} sur {{total}}',
  gpu: 'CUDA',
  verified: 'Calcul tensoriel vérifié',
  torch_not_installed: 'PyTorch absent',
  cuda_unavailable: 'CUDA indisponible',
  probe_failed: 'Échec de la vérification CUDA',
  cudaDetails: 'PyTorch {{torch}} · CUDA {{cuda}}',
  unknown: 'Inconnu',
  interpreter_unavailable:
    'Configurez l’environnement Python de Hodos, puis relancez l’application.',
  launch_failed:
    'Le processus Python n’a pas démarré. Vérifiez le chemin de l’interpréteur et relancez Hodos.',
  startup_timeout:
    'Le moteur a mis trop de temps à démarrer. Consultez les diagnostics locaux et relancez Hodos.',
  startup_protocol:
    'Le moteur n’a pas terminé l’initialisation. Vérifiez l’installation du moteur et relancez Hodos.',
  exited: 'Le moteur s’est arrêté. Relancez Hodos pour démarrer une nouvelle session.',
  desktop_required: 'Ouvrez Hodos dans l’application de bureau pour vous connecter au moteur.',
  request_failed:
    'Le moteur n’a pas répondu à la requête locale. Vérifiez à nouveau ou relancez Hodos.',
  version_mismatch:
    'Les versions de l’API du moteur et de l’application sont incompatibles. Mettez-les à jour ensemble.',
  preferences: 'Préférences',
  language: 'Langue',
  theme: 'Apparence',
  system: 'Selon le système',
  light: 'Clair',
  dark: 'Sombre',
  language_en: 'English',
  language_fr: 'Français',
  language_ko: '한국어',
} satisfies Record<keyof typeof en, string>;
