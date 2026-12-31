*** Settings ***
Documentation     Trace real source files through the public in-process API.
Library           rf_rag.robot_library.RFRagLibrary    WITH NAME    RAG
Library           Collections

*** Variables ***
${DEMO}           ${CURDIR}${/}..${/}..${/}rf_rag${/}web${/}demo

*** Test Cases ***
Trace A Test Through A Resource
    ${ctx}=    RAG.Get Full Context    Complete checkout    ${DEMO}
    Length Should Be    ${ctx}[tests]    2
    Length Should Be    ${ctx}[calls]    3
    Should Be Equal    ${ctx}[definition][source]    checkout.resource

Inventory A French Suite And Local Gherkin
    ${graph}=    RAG.Analyze Workspace    ${DEMO}
    Should Be Equal    ${graph}[scenarios][0][name]    Achat en magasin
    ${ctx}=    RAG.Get Full Context    Achat en magasin    ${DEMO}    boutique.robot
    Should Be Equal    ${ctx}[calls][1][name]    Commandes.Valider la commande
