Partie C : Réflexion système
Production : « j'ai payé mais je n'ai pas accès au cours »
1.	Identifier la commande (via order_id ou email/téléphone) et vérifier son statut en base.
2.	Vérifier si le webhook a été reçu dans PaymentEvent pour ce transaction_id : absent (problème agrégateur/réseau), reçu mais rejeté (signature invalide ou montant incohérent — voir les logs), ou reçu et traité mais livraison échouée (logs de l'étape de livraison).
3.	Confirmer côté agrégateur (dashboard Bictorys/Hub2) que la transaction est bien marquée "success" — élimine un problème purement applicatif si le statut diverge.
4.	Rejouer manuellement le webhook si nécessaire — sans risque de double traitement grâce à l'idempotence.
5.	Si aucune trace nulle part : escalade vers l'agrégateur avec transaction_id + heure, tout en résolvant manuellement côté client (accès accordé après vérification humaine) pour ne pas le pénaliser en attendant.
Performance : 3 leviers pour une page Next.js rapide en 3G
1.	ISR/SSG plutôt que SSR : pages générées au build ou avec revalidation périodique, pas d'aller-retour serveur à chaque visite.
2.	Images optimisées : next/image en WebP/AVIF, tailles adaptées au mobile, lazy loading sous la ligne de flottaison — souvent le plus gros poste de poids de page.
3.	JS minimal côté client : composants server par défaut, hydratation limitée aux éléments interactifs (ex: CTA sticky), pour réduire le temps de parsing sur des CPU d'entrée de gamme.
Qualité : stratégie de tests pour une petite équipe (2 devs, sans QA)
Le curseur se place sur les chemins critiques métier, pas sur la couverture exhaustive : tests automatisés systématiques sur tout ce qui touche à l'argent (paiements, webhooks) et aux données utilisateur (inscriptions, doublons), tests plus légers sur l'UI purement visuelle (revue manuelle suffisante), revue de code croisée entre les deux devs avant merge en guise de garde-fou humain, et CI bloquante sur les tests critiques. Objectif : zéro régression sur les flux argent/confiance, pas 100 % de couverture.
Dette technique : un raccourci acceptable, et son signal de remboursement
Raccourci acceptable : un honeypot plutôt qu'un CAPTCHA complet pour l'anti-bot, en phase de lancement.
Signal de remboursement : une hausse anormale d'inscriptions frauduleuses détectée a posteriori (bots contournant le honeypot, ou volume polluant les statistiques/CRM) — à ce moment, migrer vers un CAPTCHA invisible devient justifié.
