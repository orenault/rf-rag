*** Settings ***
Library    Collections

*** Variables ***
${FOO}    bar

*** Keywords ***
KW
    Log    ${FOO}
