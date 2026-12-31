*** Keywords ***
Login
    [Documentation]    Start and check a session.
    ${session}=    Open Session    demo
    Verify Session    ${session}
    Verify Session    ${session}

Open Session
    BuiltIn.Log    Starting
    [Teardown]    Close Session
