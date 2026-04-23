"""
One-time script to populate chapters and subchapters for textbook ID 1.
Run from the project root with the venv active:
    python seed_toc.py
"""
import sqlite3

DB_PATH = "textbooks.db"
TEXTBOOK_ID = 1

# (chapter_number, chapter_name, [(sub_number, sub_name, start, end), ...])
TOC = [
    (1, "Combinatorial Analysis", [
        (1,  "Introduction",                                         13, 13),
        (2,  "The Basic Principle of Counting",                      14, 14),
        (3,  "Permutations",                                         15, 16),
        (4,  "Combinations",                                         17, 20),
        (5,  "Multinomial Coefficients",                             21, 23),
        (6,  "The Number of Integer Solutions of Equations",         24, 33),
    ]),
    (2, "Axioms of Probability", [
        (1,  "Introduction",                                         34, 34),
        (2,  "Sample Space and Events",                              34, 37),
        (3,  "Axioms of Probability",                                38, 40),
        (4,  "Some Simple Propositions",                             41, 44),
        (5,  "Sample Spaces Having Equally Likely Outcomes",         45, 55),
        (6,  "Probability as a Continuous Set Function",             56, 59),
        (7,  "Probability as a Measure of Belief",                   60, 69),
    ]),
    (3, "Conditional Probability and Independence", [
        (1,  "Introduction",                                         70, 70),
        (2,  "Conditional Probabilities",                            70, 75),
        (3,  "Bayes's Formula",                                      76, 89),
        (4,  "Independent Events",                                   90, 106),
        (5,  "P(·|F) Is a Probability",                             107, 130),
    ]),
    (4, "Random Variables", [
        (1,  "Random Variables",                                    131, 134),
        (2,  "Discrete Random Variables",                           135, 137),
        (3,  "Expected Value",                                      138, 139),
        (4,  "Expectation of a Function of a Random Variable",      140, 143),
        (5,  "Variance",                                            144, 148),
        (6,  "The Bernoulli and Binomial Random Variables",         149, 157),
        (7,  "The Poisson Random Variable",                         158, 169),
        (8,  "Other Discrete Probability Distributions",            170, 178),
        (9,  "Expected Value of Sums of Random Variables",          179, 183),
        (10, "Properties of the Cumulative Distribution Function",  184, 200),
    ]),
    (5, "Continuous Random Variables", [
        (1,  "Introduction",                                        201, 204),
        (2,  "Expectation and Variance of Continuous Random Variables", 205, 208),
        (3,  "The Uniform Random Variable",                         209, 211),
        (4,  "Normal Random Variables",                             212, 222),
        (5,  "Exponential Random Variables",                        223, 229),
        (6,  "Other Continuous Distributions",                      230, 235),
        (7,  "The Distribution of a Function of a Random Variable", 236, 248),
    ]),
    (6, "Jointly Distributed Random Variables", [
        (1,  "Joint Distribution Functions",                        249, 258),
        (2,  "Independent Random Variables",                        259, 269),
        (3,  "Sums of Independent Random Variables",                270, 278),
        (4,  "Conditional Distributions: Discrete Case",            279, 281),
        (5,  "Conditional Distributions: Continuous Case",          282, 287),
        (6,  "Order Statistics",                                    288, 291),
        (7,  "Joint Probability Distribution of Functions of Random Variables", 292, 298),
        (8,  "Exchangeable Random Variables",                       299, 314),
    ]),
    (7, "Properties of Expectation", [
        (1,  "Introduction",                                        315, 315),
        (2,  "Expectation of Sums of Random Variables",             316, 332),
        (3,  "Moments of the Number of Events that Occur",          333, 339),
        (4,  "Covariance, Variance of Sums, and Correlations",      340, 348),
        (5,  "Conditional Expectation",                             349, 367),
        (6,  "Conditional Expectation and Prediction",              368, 371),
        (7,  "Moment Generating Functions",                         372, 382),
        (8,  "Additional Properties of Normal Random Variables",    383, 386),
        (9,  "General Definition of Expectation",                   387, 405),
    ]),
    (8, "Limit Theorems", [
        (1,  "Introduction",                                        406, 406),
        (2,  "Chebyshev's Inequality and the Weak Law of Large Numbers", 406, 408),
        (3,  "The Central Limit Theorem",                           409, 417),
        (4,  "The Strong Law of Large Numbers",                     418, 420),
        (5,  "Other Inequalities and a Poisson Limit Result",       421, 429),
        (6,  "Bounding the Error Probability When Approximating a Sum of Independent Bernoulli Random Variables by a Poisson Random Variable", 430, 431),
        (7,  "The Lorenz Curve",                                    432, 441),
    ]),
    (9, "Additional Topics in Probability", [
        (1,  "The Poisson Process",                                 442, 443),
        (2,  "Markov Chains",                                       444, 448),
        (3,  "Surprise, Uncertainty, and Entropy",                  449, 452),
        (4,  "Coding Theory and Entropy",                           453, 461),
    ]),
    (10, "Simulation", [
        (1,  "Introduction",                                        462, 464),
        (2,  "General Techniques for Simulating Continuous Random Variables", 465, 470),
        (3,  "Simulating from Discrete Distributions",              471, 473),
        (4,  "Variance Reduction Techniques",                       474, 479),
    ]),
    (11, "Answers to Selected Problems", [
        (0,  "Answers to Selected Problems",                        480, 481),
    ]),
    (12, "Solutions to Self-Test Problems and Exercises", [
        (0,  "Solutions to Self-Test Problems and Exercises",       482, 513),
    ]),
    (13, "Index", [
        (0,  "Index",                                               514, 530),
    ]),
]


def main():
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()

    # Clear existing data for this textbook
    cur.execute("DELETE FROM subchapters WHERE textbook_id = ?", (TEXTBOOK_ID,))
    cur.execute("DELETE FROM chapters    WHERE textbook_id = ?", (TEXTBOOK_ID,))

    for ch_num, ch_name, subs in TOC:
        cur.execute(
            "INSERT INTO chapters (textbook_id, chapter_number, name) VALUES (?, ?, ?)",
            (TEXTBOOK_ID, ch_num, ch_name),
        )
        chapter_id = cur.lastrowid

        for sub_num, sub_name, start, end in subs:
            cur.execute(
                """INSERT INTO subchapters
                   (chapter_id, textbook_id, subchapter_number, name, page_start_number, page_end_number)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (chapter_id, TEXTBOOK_ID, sub_num, sub_name, start, end),
            )

    con.commit()
    con.close()

    print(f"Done. Inserted {len(TOC)} chapters.")
    for ch_num, ch_name, subs in TOC:
        print(f"  Ch {ch_num}: {ch_name} ({len(subs)} subchapters)")


if __name__ == "__main__":
    main()
