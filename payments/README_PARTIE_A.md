Partie A : Webhook de paiement
Description
Endpoint de webhook de paiement robuste en Django REST Framework, traitant les notifications d'un agrégateur Mobile Money tout en garantissant :
•	la vérification de l'authenticité des requêtes (signature) ;
•	l'idempotence (un webhook rejoué plusieurs fois, y compris en concurrence, n'est traité qu'une seule fois) ;
•	la cohérence des données (vérification du montant payé) ;
•	un traitement atomique évitant les incohérences en base de données.
Technologies
•	Python 3
•	Django
•	Django REST Framework
•	SQLite (développement)
Installation
mkdir xarala-test
cd xarala-test
python -m venv venv
venv\Scripts\activate
pip install django djangorestframework
django-admin startproject config .
python manage.py startapp payments
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
L'API est disponible sur http://127.0.0.1:8000/api/webhooks/payment/.
Lancer les tests
python manage.py test payments
6 tests couvrent : paiement réussi, signature invalide, montant incohérent, replay séquentiel (idempotence), replay concurrent (race condition), et mise à jour du statut sur paiement échoué.
Variables de configuration
Dans settings.py :
PAYMENT_SECRET = "your_shared_secret"
Ce secret doit être identique à celui utilisé par le fournisseur de paiement.
Endpoint
POST /api/webhooks/payment/
Payload attendu :
{
    "transaction_id": "TX001",
    "order_id": 1,
    "status": "success",
    "amount": "15000.00",
    "signature": "...",
    "timestamp": "2026-07-04T12:00:00Z"
}
Choix techniques
Vérification de signature
La signature est calculée en HMAC-SHA256 à partir de la concaténation transaction_id + order_id + amount + status, avec le secret partagé PAYMENT_SECRET. La comparaison utilise hmac.compare_digest() plutôt qu'un == classique, pour éviter les attaques par timing.
Limite assumée : le timestamp n'est volontairement pas inclus dans le message signé actuellement, car il n'est pas encore exploité pour rejeter les webhooks trop anciens (voir "Améliorations possibles"). Si cette validation est ajoutée, le timestamp devra être intégré au message signé, sinon un webhook intercepté pourrait être rejoué avec un nouveau timestamp sans invalider la signature.
Idempotence
Chaque transaction est enregistrée dans PaymentEvent, avec une contrainte unique=True sur transaction_id. La logique se déroule en deux temps :
1.	Création de l'événement, via get_or_create() encapsulé dans un savepoint (transaction.atomic() imbriqué). Le flag created indique si l'événement vient d'être créé ou existait déjà.
2.	Traitement métier (mise à jour de Order, livraison), déclenché uniquement si created=True — jamais sur un replay détecté.
Cette double vérification protège contre deux scénarios distincts :
•	Replay séquentiel : le webhook est rejoué après que le premier traitement est terminé → get_or_create() retrouve l'événement existant (created=False), la vue renvoie "Already processed" sans retraiter.
•	Replay concurrent : l'agrégateur envoie deux fois le même webhook en parallèle (ex: timeout réseau qui déclenche un renvoi pendant que la première requête est encore en cours de traitement) → les deux requêtes peuvent passer le check applicatif en même temps, mais la contrainte unique=True en base lève une IntegrityError sur l'une des deux INSERT. Cette exception est catchée spécifiquement pour renvoyer 200 / "Already processed", plutôt que de laisser remonter une erreur 500.
Un test dédié (test_concurrent_replay_integrity_error) simule ce second scénario en mockant get_or_create() pour vérifier que l'IntegrityError est bien gérée proprement.
Transaction atomique
Le traitement métier (mise à jour de Order.status + livraison simulée) est encapsulé dans transaction.atomic(), distinct du savepoint utilisé pour la création de PaymentEvent. Cette séparation isole la zone à risque de concurrence (création de l'événement) du reste du traitement, qui n'a besoin d'être exécuté qu'une seule fois de toute façon grâce au flag created.
Vérification du montant
Le montant reçu est typé en DecimalField dès le serializer (pas de comparaison de chaînes ni de cast float, qui introduirait des erreurs d'arrondi sur des montants FCFA). Il est comparé directement à order.amount, également un Decimal. En cas de différence, la commande n'est pas validée et l'anomalie est journalisée via logger.warning.
Codes de réponse HTTP et comportement de retry de l'agrégateur
Le sujet précise que l'agrégateur rejoue le webhook sur toute réponse non-2xx. Voici les choix faits pour chaque cas d'échec, et pourquoi :
Cas	Code renvoyé	Justification
Signature invalide	401	Erreur non transitoire : rejouer avec la même signature ne la rendra jamais valide. Un retry de l'agrégateur n'a aucune chance d'aboutir ; l'anomalie est loggée pour investigation manuelle plutôt que de compter sur un retry automatique.
Commande introuvable (404)	404	Erreur potentiellement transitoire (ex: léger décalage entre la création de la commande côté application et la réception du webhook) : un retry de l'agrégateur peut légitimement résoudre le problème une fois la commande créée.
Montant incohérent	400	Erreur non transitoire comme la signature invalide : le montant ne changera pas entre deux replays. L'anomalie est tracée en log pour investigation, pas de retry automatique attendu ni utile.
Replay détecté (idempotence)	200	Le webhook a déjà été traité (ou l'est en cours de traitement concurrent) : il faut confirmer explicitement le succès à l'agrégateur pour qu'il arrête de le rejouer, même si aucun nouveau traitement n'a lieu.
Limite assumée : renvoyer 401/400 sur des erreurs non transitoires suppose que l'agrégateur ne s'acharne pas indéfiniment sur ces codes précis (comportement à vérifier avec la documentation réelle de l'agrégateur en production — Bictorys/Hub2). Une alternative plus défensive serait de renvoyer 200 même sur ces erreurs pour stopper tout retry, en s'appuyant uniquement sur les logs/alertes pour la détection d'anomalie — ce choix reste discutable et documenté ici comme un arbitrage assumé, pas une certitude.
Livraison
Sur paiement validé, la livraison est simulée via un log. En production, cette étape serait remplacée par un appel HTTP vers un autre service, une tâche asynchrone (Celery), ou l'envoi d'un message dans une file (RabbitMQ, Kafka).
Statuts de commande
Order.status gère désormais trois valeurs : pending, paid, failed. Un paiement status=failed reçu via webhook met à jour la commande en conséquence, plutôt que de la laisser indéfiniment pending (ambiguïté entre "en attente de paiement" et "paiement refusé").
Tests
python manage.py test payments
Scénarios couverts :
•	paiement valide (et mise à jour du statut paid) ;
•	signature invalide ;
•	montant incohérent ;
•	replay du même webhook (idempotence séquentielle) ;
•	replay concurrent (idempotence sous concurrence, via IntegrityError) ;
•	paiement échoué (mise à jour du statut failed).
Limites assumées
•	DEBUG=True et secret en clair dans settings.py — acceptable en développement/test, à externaliser en variables d'environnement en production.
•	Le timestamp n'est pas encore utilisé pour rejeter les webhooks trop anciens, ni inclus dans la signature (voir "Choix techniques — Vérification de signature").
•	Pas de protection dédiée contre les attaques par rejeu au sens strict (un attaquant qui intercepte un webhook valide et le rejoue tel quel serait actuellement traité comme un replay légitime et recevrait "Already processed" — sans risque de double traitement, mais sans détection d'intrusion non plus).
•	Les tests de concurrence sont simulés par mock, pas exécutés avec de vrais threads/process concurrents — SQLite en mémoire limite la simulation réaliste de verrous DB.
Améliorations possibles
Avec davantage de temps :
•	validation stricte du timestamp (inclus dans la signature) afin de rejeter les webhooks trop anciens et renforcer la protection anti-rejeu ;
•	mise en file de la livraison avec Celery, plutôt qu'un traitement synchrone ;
•	gestion de statuts de paiement supplémentaires (pending, cancelled, refunded) ;
•	monitoring et métriques (Prometheus/Grafana) sur les anomalies (signature invalide, montant incohérent) pour détection proactive ;
•	documentation OpenAPI/Swagger.
Transparence sur l'usage de l'IA
Django, DRF et les mécanismes de paiement mobile money étaient des technologies nouvelles pour moi au moment de ce test — mon expérience s'appuie sur une licence en génie logiciel, sans pratique préalable de cette stack spécifique. J'ai utilisé un assistant IA de façon intensive pour apprendre les patterns Django/DRF, comprendre les mécanismes sous-jacents (transactions atomiques, contraintes d'unicité, HMAC), et identifier des problèmes que je n'aurais pas anticipés seul (notamment la race condition sur l'idempotence sous replay concurrent).
