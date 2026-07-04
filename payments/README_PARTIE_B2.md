Partie B2 : API d'inscription anti-doublons
Contexte
API Django REST Framework permettant l'inscription à un événement gratuit à fort trafic, avec anti-doublons, anti-abus et notification webhook sortante.
Installation
# Cloner le dépôt et se placer dedans
git clone <repository_url>
cd xarala_test
# Créer et activer un environnement virtuel
python -m venv venv
venv\Scripts\activate        # Windows
source venv/bin/activate     # macOS/Linux
# Installer les dépendances
pip install -r requirements.txt
# Appliquer les migrations
python manage.py migrate
Lancer le serveur
python manage.py runserver
L'API est disponible sur http://127.0.0.1:8000/api/registrations/.
Lancer les tests
python manage.py test registrations
7 tests couvrent : inscription valide, doublon email, doublon téléphone, téléphone invalide, rate limiting, honeypot (anti-bot), et une race condition simulée sur l'anti-doublons.
Endpoint
POST /api/registrations/
{
  "name": "Adji Cisse",
  "email": "adji@example.com",
  "phone_whatsapp": "+221771234567",
  "city": "Dakar"
}
Réponses possibles :
•	201 Created — inscription créée
•	200 OK — {"message": "Already registered"} si email ou téléphone déjà utilisé
•	400 Bad Request — validation échouée (téléphone non international, champ manquant, etc.)
•	429 Too Many Requests — quota de requêtes dépassé (voir Rate limiting)
•	500 Internal Server Error — erreur inattendue
Choix techniques
Anti-doublons (email OU téléphone)
Le check se fait à deux niveaux :
1.	Niveau applicatif : une requête filter(Q(email=...) | Q(phone_whatsapp=...)) avant toute écriture. Rapide et suffisant en trafic normal, mais pas fiable seul sous forte concurrence.
2.	Niveau base de données : les champs email et phone_whatsapp du modèle Registration ont une contrainte unique=True. Si deux requêtes concurrentes passent le check applicatif en même temps (cas réaliste lors d'un pic de trafic post-publicité), la contrainte DB lève une IntegrityError, que la vue catche pour renvoyer une réponse 200 propre plutôt qu'un 500.
Cette double vérification évite à la fois les requêtes DB inutiles (cas courant) et les doublons silencieux sous charge (cas critique). Un test dédié (test_race_condition_integrity_error) simule ce scénario en mockant le check applicatif pour vérifier que la contrainte DB protège malgré tout.
L'email est normalisé (.lower().strip()) avant comparaison pour éviter les faux négatifs du type Adji@Example.com vs adji@example.com.
Rate limiting
AnonRateThrottle de DRF, configuré à 10 requêtes/minute par IP (settings.py). Choix simple et suffisant pour ce périmètre de test.
Limite assumée : le throttle est basé sur l'IP. En contexte ouest-africain, plusieurs utilisateurs mobiles peuvent partager la même IP publique (NAT opérateur, proxy). Un pic de trafic légitime provenant du même réseau pourrait donc être bridé à tort. Une évolution possible serait un throttle combiné IP + fingerprint device, ou une file d'attente (queue) plutôt qu'un rejet sec.
Anti-abus / anti-bot
Un champ honeypot (website) est ajouté à la charge utile attendue. Ce champ est caché en CSS côté frontend (display:none ou positionné hors écran — pas type="hidden", plus facilement détecté par les bots). Un humain ne le remplit jamais ; un bot qui remplit tous les champs du formulaire le remplit.
Si ce champ est présent et non vide, la requête est silencieusement acceptée (201) sans qu'aucune inscription ne soit créée ni qu'aucun webhook ne soit déclenché — l'objectif est de ne pas révéler au bot qu'il a été détecté.
Limite assumée : un honeypot ne bloque pas les bots sophistiqués qui exécutent du JS et détectent les champs invisibles. Pour un événement à fort enjeu, un CAPTCHA (reCAPTCHA v3 invisible) ou une vérification de délai minimum de soumission serait un complément pertinent.
Webhook sortant
Après création réussie d'une inscription, send_registration_webhook() est appelé via transaction.on_commit() — c'est-à-dire uniquement si la transaction DB a été validée avec succès, pour ne jamais notifier un enregistrement qui n'existe finalement pas en base.
Le webhook retente 3 fois avec un backoff exponentiel (1s, 2s, 4s) en cas d'échec réseau, avant d'abandonner et de logger l'échec. Le webhook échoué n'est pas mis en file d'attente pour un retry différé — voir "Ce que je ferais avec plus de temps".
Limites assumées
•	DEBUG=True et secrets en clair dans settings.py — acceptable en développement/test, à externaliser via variables d'environnement en production.
•	Pas de CAPTCHA, honeypot uniquement (voir ci-dessus).
•	Le rate limiting est par IP, pas par utilisateur authentifié (l'endpoint est public, sans authentification).
•	Les tests de concurrence sont simulés (mock), pas exécutés avec de vrais threads/process concurrents — SQLite en mémoire limite la simulation réaliste de verrous DB.
•	Tests manuels supplémentaires effectués via Postman pour valider le comportement HTTP réel (rate limiting, headers de réponse, honeypot) en complément des tests automatisés.
Ce que je ferais avec plus de temps
•	File d'attente (Celery + Redis) pour les webhooks échoués, avec retry différé et alerting, plutôt qu'un retry synchrone bloquant la réponse HTTP.
•	CAPTCHA invisible en complément du honeypot pour une protection anti-bot plus robuste.
•	Test de charge réel (locust ou k6) pour valider le comportement sous pic de trafic, au-delà des tests unitaires.
•	Dashboard admin simple pour visualiser les tentatives bloquées (doublons, honeypot, rate limit) — utile pour détecter une campagne de bots en cours.
Transparence sur l'usage de l'IA
Django, DRF et les mécanismes de paiement mobile money étaient des technologies nouvelles pour moi au moment de ce test — mon expérience s'appuie sur une licence en génie logiciel, sans pratique préalable de cette stack spécifique. J'ai utilisé un assistant IA de façon intensive pour apprendre les patterns Django/DRF, comprendre les mécanismes sous-jacents (transactions atomiques, contraintes d'unicité, throttling), et identifier des problèmes que je n'aurais pas anticipés seul (notamment la race condition sur l'anti-doublons sous fort trafic concurrent).

