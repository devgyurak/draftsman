using AC = Acme;
using AW = Acme.Web;
using GA = global::Acme;
using GW = global::Acme.Web;
namespace App
{
    using AM = Acme.Core;
    using SL = System.Collections.Generic.List<Acme.Core.Order>;
    using DI = System.Collections.Generic.Dictionary<string, Acme.Core.Model.Item>;
    using GL = global::System.Collections.Generic.List<global::Acme.Core.Order>;

    public class A
    {
        public AC.Core.Order F1;
        public AC::Core.Order F2;
        public AW.Api.Ctl F3;
        public AW::Api.Ctl F4;
        public GA.Core.Order F5;
        public GA::Core.Model.Item F6;
        public AM.Model.Item F7;
        public AM::Model.Item F8;
        public GW::Api.Ctl F9;
        public SL F10;
        public DI F11;

        public object B1() => AC.Core.Order.Make();
        public object B2() => new AW::Api.Ctl();
        public object B3() => new GA::Core.Order();
        public object B4() => typeof(AM.Model.Item);
        public object B5() => GW.Api.Ctl.Equals(null, null);
        public object B6() => AC::Core.Model.Item.N;
        public object B7() => new SL();
        public object B8() => new GL();
    }
    public class C : AC.Core.Order { }
    public class D : GA::Core.Order { }
    public class E : SL { }
    public class G : DI { }
    public class H : System.Collections.Generic.List<Acme.Core.Order> { }
    public class I : GL { }
}
