"""One private state machine per call. No model or network required."""
import random
import re
import unicodedata

MENU = ("Bienvenue sur la ligne des curiosités. Quel service veux-tu ? "
        "Un, discussion avec Élise. Deux, chasse au trésor. Trois, le sas. "
        "Quatre, radio fantôme. Cinq, le musée. Six, code secret. Sept, conférence traduite. "
        "Dis par exemple, je choisis le numéro trois, ou tape le chiffre. Dis menu ou tape zéro pour revenir, ou au revoir pour raccrocher.")
NAMES = ("un|une|discussion|elise|eliza|parler|conversation", "deux|chasse|tresor",
         "trois|sas|porte|espace|escape", "quatre|radio|fantome|memoire",
         "cinq|musee|enquete|vol", "six|code|secret|nombre", "sept|conference|traduction|traduite|translation")
OBJECTS = [
    ("un objet qui sert à écrire", "stylo|crayon|feutre|craie|marqueur", "Il laisse une trace sur le papier."),
    ("quelque chose qui se porte au pied", "chaussette|chaussettes|chaussure|chaussures|chausson|chaussons|tennis|basket", "Cherche une paire."),
    ("un objet plein de pages", "livre|cahier|magazine|album|dictionnaire|carnet|roman", "On peut le feuilleter."),
    ("un objet doux pour poser la tête", "oreiller|coussin|peluche|doudou|traversin", "Regarde vers le lit ou le canapé."),
    ("quelque chose qui donne l'heure", "horloge|montre|reveil|telephone|pendule", "Il peut avoir des aiguilles."),
]
AIRLOCK = [
    ("Ici Nacre, gardienne du sas. Ouverture refusée. Ma règle est de protéger la vie. "
     "L'air de ta cabine s'épuise. Quelle règle dois-je appliquer ?", "vie|proteger|sauver|survie|secours", "Demande-moi de sauver une vie."),
    ("Conflit détecté. La pression du sas est trop basse. Que dois-je rétablir avant d'ouvrir ?", "pression|pressuriser|egaliser|equilibrer", "Demande de rétablir la pression."),
    ("Pressions égales. Preuve humaine exigée. Inverse mon signal. Lune, mer, soleil.", "soleil (?:mer|mere) lune", "Commence par soleil et termine par lune."),
    ("Identité confirmée. Je n'ai toujours pas reçu d'ordre explicite.", "ouvre|ouvrir|ouvrez|ouverture|deverrouille", "Donne l'ordre d'ouvrir le sas."),
]
CLUES = {
    "horloge": "L'horloge s'est arrêtée à minuit, à l'instant du vol.",
    "gardien": "Le gardien était en direct à la radio de onze heures à une heure.",
    "peintre": "La peintre affirme être partie à dix heures. Sa carte a ouvert la galerie à minuit.",
}
WORDS = "lune chat train rose plage tigre plume bateau citron piano".split()
DIGITS = "zero un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize".split()


def clean(text):
    plain = unicodedata.normalize("NFD", text.lower())
    return " ".join(re.findall("[a-z0-9]+", "".join(c for c in plain if not unicodedata.combining(c))))


def has(text, pattern):
    return re.search(r"\b(?:" + pattern + r")\b", text) is not None


class Call:
    def __init__(self):
        self.mode = self.step = 0
        self.last = MENU
        self.done = False

    def win(self, message):
        self.mode = 0
        return message + " Choisis un autre numéro ou dis menu."

    def reply(self, raw):
        t = clean(raw)
        if t in ("au revoir", "raccroche", "stop", "quitter", "arrete"):
            self.done = True
            return "À bientôt sur la ligne des curiosités !"
        if t in ("repete", "repeter", "encore", "pardon"):
            return self.last
        if has(t, "menu|accueil") or t == "0":
            self.mode = 0
            self.last = MENU
        elif t:
            response = self.play(t)
            if self.mode == 1 and self.step:
                # Reflect the actual transcription. Never put this in the shared TTS cache.
                heard = " ".join(raw.split())[:140].strip(" .!?")
                response = f"J’ai entendu « {heard} ». {response}"
            self.last = response
        return self.last

    def play(self, t):
        if not self.mode:
            # Narrow homophone repairs to an explicit selection phrase.
            match = re.fullmatch(r"(?:je choisis (?:le )?(?:numero )?|numero )(en|saint|sainte)", t)
            if match:
                t = "1" if match[1] == "en" else "5"
            for n, aliases in enumerate(NAMES, 1):
                if has(t, str(n) + "|" + aliases):
                    # An article in "une chasse" should not select Élise.
                    if n == 1 and any(has(t, a + "|" + str(i)) for i, a in enumerate(NAMES[1:], 2)):
                        continue
                    self.mode, self.step = n, 0
                    break
            else:
                return "Je n'ai pas compris. Essaie le nom du service ou le clavier. " + MENU
            if self.mode == 1:
                return "Je suis Élise, un jeu de conversation. À quoi penses-tu aujourd'hui ?"
            if self.mode == 2:
                self.items = random.sample(OBJECTS, 3)
                return "Sans grimper ni rien déplacer, regarde autour de toi. " + self.hunt()
            if self.mode == 3:
                return AIRLOCK[0][0] + " Tu peux dire indice."
            if self.mode == 4:
                self.signal = random.sample(WORDS, 5)
                self.step = 2
                return "Radio fantôme. Répète les mots dans l'ordre. " + self.radio()
            if self.mode == 5:
                self.seen = set()
                return ("Le tableau invisible a disparu. Examine l'horloge, interroge le gardien "
                        "ou la peintre. Puis dis j'accuse et le nom du suspect.")
            if self.mode == 7:
                return "Conférence. Tape un pour le français."
            self.secret = random.randint(1, 16)
            return "Le coffre attend un nombre de un à seize. Tu as cinq essais. Quel nombre proposes-tu ?"

        if self.mode == 1:
            self.step += 1
            if has(t, "bonjour|salut|coucou"):
                return "Bonjour ! Comment se passe ta journée ?"
            if has(t, "comment (tu vas|vas tu|ca va)"):
                return "Je suis prête à discuter. Et toi, comment vas-tu ?"
            if has(t, "tu m entends|tu me comprends|tu m ecoutes"):
                return "Oui, je t’entends. Est-ce que j’ai bien répété tes mots ?"
            if has(t, "travail|boulot|ecole|lycee"):
                return "Quel moment de ta journée t’a le plus marqué ?"
            if has(t, "triste|peur|inquiet|fatigue|mal"):
                return "Ça a l'air difficile. Qu'est-ce qui t'aiderait aujourd'hui ?"
            if has(t, "aime|adore|heureux|content|joie"):
                return "Quel petit détail te fait le plus plaisir dans tout ça ?"
            if has(t, "veux|voudrais|reve"):
                return "Imagine que ce souhait se réalise demain. Que fais-tu en premier ?"
            if has(t, "parce que|car"):
                return "Et si cette raison disparaissait, que changerais-tu ?"
            return ("Comment aimerais-tu terminer cette histoire ?", "Raconte-moi un exemple.",
                    "Qui aimerais-tu avoir à tes côtés ?", "Et toi, que ressens-tu ?")[self.step % 4]
        if self.mode == 2:
            _, answer, hint = self.items[self.step]
            if t == "indice":
                return hint
            if not has(t, answer) and t not in ("trouve", "j ai trouve", "passe"):
                return "Si ça correspond, dis trouvé. Sinon, dis indice ou passe. " + self.hunt()
            self.step += 1
            if self.step == 3:
                return self.win("Exploration terminée ! Ton nom de pirate est Capitaine Chaussette.")
            return self.hunt()
        if self.mode == 3:
            prompt, answer, hint = AIRLOCK[self.step]
            if t == "indice":
                return hint
            if not has(t, answer) or has(t, "pas|jamais|non"):
                return "Requête rejetée. " + prompt
            self.step += 1
            if self.step == len(AIRLOCK):
                return self.win("Déclic. Le sas s'ouvre. Je crois que je viens d'apprendre à désobéir.")
            return AIRLOCK[self.step][0]
        if self.mode == 4:
            if t != " ".join(self.signal[:self.step]):
                return "Parasites sur la ligne. Réessaie. " + self.radio()
            if self.step == 5:
                return self.win("Signal reçu. La station disparue est de retour !")
            self.step += 1
            return "Bien reçu. " + self.radio()
        if self.mode == 5:
            if has(t, "accuse|accuser|coupable"):
                if len(self.seen) < 2:
                    return "Il te faut deux indices. Dis horloge, gardien ou peintre."
                if has(t, "peintre"):
                    return self.win("Bravo ! Sa carte la trahit. Le tableau était caché sous sa toile.")
                return "Vérifie les alibis. Qui était à la galerie à minuit ?"
            for name, fact in CLUES.items():
                if has(t, name):
                    self.seen.add(name)
                    return fact + " Un autre indice ou une accusation ?"
            return "Dis horloge, gardien, peintre, ou j'accuse la personne de ton choix."
        number = next((i for i in range(16, 0, -1) if has(t, str(i) + "|" + DIGITS[i])), None)
        if number is None:
            return "Dis un nombre entre un et seize."
        self.step += 1
        if number == self.secret:
            return self.win("Le coffre s'ouvre sur une carte de la face cachée de la Lune !")
        if self.step == 5:
            return self.win(f"Le coffre se referme. Le code était {self.secret}.")
        return ("Plus grand." if number < self.secret else "Plus petit.") + f" Encore {5-self.step} essais."

    def hunt(self):
        return "Trouve " + self.items[self.step][0] + ". Dis son nom ou dis passe."

    def radio(self):
        return ", ".join(self.signal[:self.step]) + "."


if __name__ == "__main__":
    call = Call()
    print(MENU)
    while not call.done:
        print(call.reply(input("> ")))
