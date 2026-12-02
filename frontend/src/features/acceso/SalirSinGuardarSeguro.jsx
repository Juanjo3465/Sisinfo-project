import { Component } from 'react';
import { SalirSinGuardar } from '../../components/layout/index.js';

class LimiteRouter extends Component {
  constructor(props) {
    super(props);
    this.state = { fallo: false };
  }

  static getDerivedStateFromError() {
    return { fallo: true };
  }

  render() {
    if (this.state.fallo) return null;
    return this.props.children;
  }
}

export function SalirSinGuardarSeguro({ hayCambios }) {
  return (
    <LimiteRouter>
      <SalirSinGuardar hayCambios={hayCambios} />
    </LimiteRouter>
  );
}
