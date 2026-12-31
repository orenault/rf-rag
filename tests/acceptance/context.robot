*** Settings ***
Documentation     Direct dependencies from RF source files, without an embedding model.
Library           rf_rag.robot_library.RFRagLibrary    WITH NAME    RAG
Library           Collections

*** Variables ***
${ROOT}           ${CURDIR}${/}fixtures

*** Test Cases ***
Return Only Direct Calls With No Duplicates
    ${context}=    RAG.Get Keyword Context    LOGIN    ${ROOT}
    Should Be Equal    ${context}[keyword]    LOGIN
    ${expected}=    Create List    Open Session    Verify Session
    Lists Should Be Equal    ${context}[calls]    ${expected}

Normalize Keyword Names And Include Teardown
    ${context}=    RAG.Get Keyword Context    open_session    ${ROOT}
    ${expected}=    Create List    BuiltIn.Log    Close Session
    Lists Should Be Equal    ${context}[calls]    ${expected}

Restrict Context To The Selected Workspace
    ${other}=    RAG.Get Keyword Context    Login    ${CURDIR}${/}..${/}unit${/}data${/}metadata${/}small
    Should Be Empty    ${other}[calls]
    ${context}=    RAG.Get Keyword Context    KW One    ${CURDIR}${/}..${/}unit${/}data${/}metadata${/}small
    ${expected}=    Create List    Log
    Lists Should Be Equal    ${context}[calls]    ${expected}

Unknown Keyword Has No Calls
    ${context}=    RAG.Get Keyword Context    Unknown    ${ROOT}
    Should Be Equal    ${context}[keyword]    Unknown
    Should Be Empty    ${context}[calls]

Reject An Invalid Workspace Or A Blank Name
    Run Keyword And Expect Error    *HTTP 400*    RAG.Get Keyword Context    Login    ${ROOT}${/}missing
    Run Keyword And Expect Error    *HTTP 422*    RAG.Get Keyword Context    ${SPACE}    ${ROOT}
