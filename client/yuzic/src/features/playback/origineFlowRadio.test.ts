import { energiaMedia, origineDaMostrare, puntiEnergia, type OrigineFlowRadio } from './origineFlowRadio';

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

describe('energia', () => {
  it('va in punti interi, senza −0', () => {
    expect(puntiEnergia(-0.204)).toBe(-20);
    expect(Object.is(puntiEnergia(-0.001), 0)).toBe(true);
  });

  it('la media conta solo i brani da suonare con la stessa origine', () => {
    const passo = (differenzaEnergia?: number, lotto = 2): OrigineFlowRadio => ({ ...calmo, lotto, differenzaEnergia });
    const mostrata = passo(-0.1);

    expect(energiaMedia([passo(-0.9), null, mostrata, passo(-0.3), passo(), passo(0.8, 1)], 1, mostrata)).toBe(-20);
    expect(energiaMedia([null, passo()], 0, mostrata)).toBeNull();
  });
});
