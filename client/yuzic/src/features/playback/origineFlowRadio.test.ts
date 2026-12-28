import { origineDaMostrare, type OrigineFlowRadio } from './origineFlowRadio';

const radio: OrigineFlowRadio = { tipo: 'radio', seme: 'A' };
const calmo: OrigineFlowRadio = { tipo: 'tranquillo', seme: 'B' };

describe('origineDaMostrare', () => {
  it('sul brano di partenza mostra l\'origine di quelli che lo seguono', () => {
    expect(origineDaMostrare([null, radio, radio], 0)).toBe(radio);
  });

  it('non guarda i brani già ascoltati', () => {
    expect(origineDaMostrare([radio, radio, calmo], 2)).toBe(calmo);
    expect(origineDaMostrare([radio, null], 1)).toBeNull();
  });

  it('una coda senza brani di FlowRadio non ne ha una', () => {
    expect(origineDaMostrare([null, null], 0)).toBeNull();
    expect(origineDaMostrare([], 0)).toBeNull();
  });
});
