"""Parser package for RF-RAG.

Ce package contient les utilitaires de parsing pour les artefacts Robot Framework,
y compris :

- parse_robot_file : parser léger pour fichiers `.robot`
- parse_resource_file : parser léger pour fichiers `.resource`
"""

from .robot_parser import RobotSuite, RobotTestCase, RobotKeyword, parse_robot_file
from .resource_parser import ResourceFile, ResourceKeyword, parse_resource_file

__all__ = [
    "RobotSuite",
    "RobotTestCase",
    "RobotKeyword",
    "parse_robot_file",
    "ResourceFile",
    "ResourceKeyword",
    "parse_resource_file",
]
