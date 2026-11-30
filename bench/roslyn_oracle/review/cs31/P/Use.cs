using S = System;
using SC = System.Collections;
using SCG = System.Collections.Generic;
namespace App
{
    using IH = Lib.IHandler<Lib.Order>;
    using IE = System.Collections.Generic.IEnumerable<Lib.Order>;
    using LO = Lib.Box<Lib.Order>;
    using RB = Lib.Rec<Lib.Order>;
    using CMP = System.IComparable<Lib.Order>;

    public class E1 : S.Exception { }
    public class E2 : System.Exception { }
    public class E3 : SC.ArrayList { }
    public class E4 : SC.Generic.List<Lib.Order> { }
    public class E5 : SCG.List<Lib.Order> { }
    public class E6 : SC.Mine.Bag { }
    public abstract class E7 : S.IDisposable { public abstract void Dispose(); }
    public abstract class E8 : System.IDisposable { public abstract void Dispose(); }
    public class H1 : IH { }
    public class H2 : Lib.IHandler<Lib.Order> { }
    public interface H3 : IE { }
    public interface H4 : System.Collections.Generic.IEnumerable<Lib.Order> { }
    public interface H5 : CMP { }
    public interface H6 : System.IComparable<Lib.Order> { }
    public class H7 : GL { }
    public class H8 : GH, Lib.IPlain { }
    public record R1(Lib.Order V) : RB(V);
    public class P1(int n) : LO() { }
    public struct S1 : IH { }
    public class A
    {
        public S.Action F1;
        public SC.Generic.List<Lib.Order> F2;
        public SC.Mine.Bag F3;
        public SCG.Dictionary<string, Lib.Order> F4;
        public S.Collections.Mine.Bag F5;
        public object B1() => new SC.Generic.List<Lib.Order>();
        public void B2() => S.Console.WriteLine();
        public object B3() => new SC.Mine.Bag();
        public object B4() => new S.Collections.Mine.Bag();
        public object B5() => new SCG.List<Lib.Order>();
        public object B6() => S.Collections.Mine.Bag.Equals(null, null);
        public object B7() => new GL();
    }
}
namespace Shop.Inner
{
    public class Z
    {
        public System.Collections.Generic.Dictionary<global::Lib.Order, Lib.Order> F1;
        public global::Lib.Box<Lib.Order>.Inner F2;
        public global::Lib.Box<global::Lib.Box<int>.Inner>.Inner F3;
        public object B1() => new global::Lib.Box<Lib.Order>.Inner();
    }
}
