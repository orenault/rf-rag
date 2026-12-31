*** Settings ***
Documentation     Index and query an existing RF workspace without executing its sources.
Library           rf_rag.robot_library.RFRagLibrary    WITH NAME    RAG
Library           Collections

*** Variables ***
${WORKSPACE}      ${CURDIR}${/}..${/}functionnal${/}data${/}index_local${/}workspace

*** Test Cases ***
Service Reports Its Version
    ${service}=    RAG.Get Service Status
    Should Be Equal    ${service}[status]    ok
    Should Be Equal    ${service}[name]    rf-rag
    Should Not Be Empty    ${service}[version]

Index A Suite, A Resource And A Python Library
    ${index}=    RAG.Index Local Workspace    ${WORKSPACE}
    Should Be Equal As Integers    ${index}[keywords_indexed]    3
    Should Be Equal As Integers    ${index}[testcases_indexed]    1
    Should Be Equal As Integers    ${index}[suites_found]    1
    Should Be Equal As Integers    ${index}[resources_found]    1
    Should Be Equal As Integers    ${index}[python_libraries_found]    1
    ${libraries}=    RAG.List Libraries    ${WORKSPACE}
    Should Be Equal    ${libraries}[0][library]    ExampleLibrary
    Should Be Equal    ${libraries}[0][keywords][0][name]    first_keyword
    ${keywords}=    RAG.List Keywords    ${WORKSPACE}    kind=resource
    Length Should Be    ${keywords}    1
    Should Be Equal    ${keywords}[0][name]    KW1
    ${tests}=    RAG.List Test Cases    ${WORKSPACE}
    Length Should Be    ${tests}    1
    Should Be Equal    ${tests}[0][name]    My Test Case

Find A Keyword By Its Documentation
    ${response}=    RAG.Search Documents    Keyword from resource    root=${WORKSPACE}    doc_type=keyword
    Should Be Equal    ${response}[status]    ready
    Length Should Be    ${response}[results]    1
    ${hit}=    Get From List    ${response}[results]    0
    Should Be Equal    ${hit}[metadata][name]    KW1
    Should Be Equal    ${hit}[metadata][kind]    resource
    Should Be Equal    ${hit}[match]    documentation
    Should End With    ${hit}[metadata][source]    res.resource

Filter By Test Case And Respect The Result Limit
    ${response}=    RAG.Search Documents    my_test_case    root=${WORKSPACE}    doc_type=testcase
    Should Be Equal    ${response}[results][0][metadata][name]    My Test Case
    Should Be Equal    ${response}[results][0][match]    exact_name
    ${limited}=    RAG.Search Documents    KW    root=${WORKSPACE}    limit=1
    Length Should Be    ${limited}[results]    1
    ${missing}=    RAG.Search Documents    KW1    root=${WORKSPACE}    doc_type=testcase
    Should Be Empty    ${missing}[results]

Report Invalid Inputs Instead Of Empty Results
    Run Keyword And Expect Error    *HTTP 400*    RAG.Index Local Workspace    ${WORKSPACE}${/}missing
    Run Keyword And Expect Error    *HTTP 422*    RAG.Search Documents    KW1    mode=semantic    root=${WORKSPACE}

Index And Search With Local MiniLM
    [Tags]    model
    RAG.Index Local Workspace    ${WORKSPACE}
    ${stats}=    RAG.Get Index Statistics
    Should Be True    ${stats}[index][enabled]
    Should Be Equal As Integers    ${stats}[index][documents]    4
    ${vector}=    RAG.Search Documents    KW2    mode=semantic    doc_type=keyword    limit=1
    Should Be Equal    ${vector}[status]    ready
    Should Be Equal    ${vector}[results][0][metadata][name]    KW2
    Dictionary Should Contain Key    ${vector}[results][0]    score
    ${text}=    RAG.Search Documents    KW2    root=${WORKSPACE}    doc_type=keyword    limit=1
    Should Be Equal    ${text}[results][0][id]    ${vector}[results][0][id]
    ${semantic}=    RAG.Search Documents    Keyword from resource    mode=semantic    doc_type=keyword    limit=1
    Should Be Equal    ${semantic}[results][0][metadata][name]    KW1
