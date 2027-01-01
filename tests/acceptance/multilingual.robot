Language: fr
Language: Japanese
*** Paramètres ***
Bibliothèque    rf_rag.robot_library.RFRagLibrary    AS    RAG

*** Cas de test ***
Résolution BDD
    Étant donné que Session prête
    Lorsque Session prête
    その時 Session prête
    Et que Session prête
    Mais qu' Session prête
    Given Session prête
    Étant donné que Profil actif
    ${ctx}=    RAG.Get Full Context    Résolution BDD    ${CURDIR}    multilingual.robot
    Should Be Equal    ${ctx}[calls][0][definition][name]    Session prête
    Should Be Equal    ${ctx}[calls][2][language]    ja
    Should Be Equal    ${ctx}[calls][5][definition][name]    Session prête
    Should Be Equal    ${ctx}[calls][6][definition][name]    que Profil actif

*** Mots-clés ***
Session prête
    No Operation

Given Session prête
    Fail    The stripped keyword should win.

que Profil actif
    No Operation
