"""React Native: finds the JavaScript bundle (plain or Hermes bytecode), reads its strings, and
lists the npm packages they name. Uses core only."""

from sdklens.frameworks.react_native.analyze import ReactNativeAnalyzer

__all__ = ["ReactNativeAnalyzer"]
